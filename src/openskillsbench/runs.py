from __future__ import annotations

import fcntl
import hashlib
import json
import os
import random
import re
import shutil
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from openskillsbench import alone, tasks, to_type
from openskillsbench.model import (
    WHOLE_PROJECT,
    AnyTask,
    Assignment,
    Attempt,
    BriefSet,
    Call,
    LimitError,
    Limits,
    Model,
    Outcome,
    PlannedReview,
    Prices,
    ReviewRequest,
    RunReview,
    Settings,
    Setup,
    SetupId,
    Skill,
    TestedTask,
    Usage,
    UserError,
)

SCHEMA = 2
CHANGES_FILE = "changes.json"
TRIES = 2
# The run's own copy of its task goes in a folder named after the task, inside this one.
TASK_COPY = "task"


@dataclass(frozen=True, slots=True)
class Order:
    settings: Settings
    setups: tuple[Setup, ...]
    task: AnyTask
    claude_code: str
    stand_in: bool
    # Where the task was read from. What scoring needs is copied from there into the run.
    task_folder: Path | None = None


@dataclass(frozen=True, slots=True)
class Run:
    folder: Path
    identity: str
    created: str
    settings: Settings
    prices_used: tuple[Prices, ...]
    task_fingerprint: str
    setups: tuple[Setup, ...]
    claude_code: str
    image_ids: tuple[str, ...]
    stand_in: bool
    plan: tuple[PlannedReview, ...]

    @property
    def id(self) -> str:
        return self.folder.name


@dataclass(frozen=True, slots=True)
class SavedReview:
    planned: PlannedReview
    outcome: Outcome
    seconds: float
    folder: Path
    # Not known for reviews from before there was a reply.
    told_to_go_on: bool | None = None


@dataclass(frozen=True, slots=True)
class Work:
    assign: Callable[[PlannedReview], Assignment]
    model: Model
    key: str
    run_review: RunReview


def identity(order: Order) -> str:
    model = order.settings.model
    facts = [
        *(setup.skill.fingerprint for setup in order.setups if setup.skill),
        order.task.fingerprint,
        model.name,
        model.address,
        order.settings.runs,
        order.claude_code,
        order.stand_in,
        alone.NOBODY,
        alone.reply(""),
        # Left out when it is not set, so that older runs can still go on.
        *([f"thinking: {model.thinking}"] if model.thinking else ()),
        *([f"context: {model.context}"] if model.context else ()),
    ]
    return hashlib.sha256(json.dumps(facts).encode()).hexdigest()


def make_plan(order: Order) -> tuple[PlannedReview, ...]:
    runs = range(1, order.settings.runs + 1)
    parts = _parts(order.task)
    each = [(setup.id, run, name) for name in parts for setup in order.setups for run in runs]
    random.Random(identity(order)).shuffle(each)  # noqa: S311
    return tuple(PlannedReview(number, *what) for number, what in enumerate(each, start=1))


def _parts(task: AnyTask) -> tuple[str, ...]:
    if isinstance(task, TestedTask):
        return tuple(problem.id for problem in task.problems)
    if isinstance(task, BriefSet):
        return tuple(brief.id for brief in task.briefs)
    return ("",)


def write_file(path: Path, data: bytes, key: str | None) -> None:
    _refuse_key(data, key, path.name)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("wb") as file:
        file.write(data)
        file.flush()
        os.fsync(file.fileno())
    temporary.replace(path)


def _refuse_key(data: bytes, key: str | None, name: str) -> None:
    if not key:
        return
    if key.encode() in data or json.dumps(key)[1:-1].encode() in data:
        raise UserError(
            f"Your API key appears in {name}, so that file was not saved. "
            "Take it out of there, and make a new key if anyone else could have seen this one."
        )


def find_unfinished(root: Path, order: Order) -> Run | None:
    wanted = identity(order)
    for file in sorted(root.glob(f"*-{wanted[:8]}/run.json"), reverse=True):
        run = load_run(file.parent)
        if run.identity == wanted:
            return run if len(saved_reviews(run)) < len(run.plan) else None
    return None


def create_run(root: Path, order: Order, image_id: str, key: str) -> Run:
    for skill in (setup.skill for setup in order.setups if setup.skill):
        for file in (path for path in skill.folder.rglob("*") if path.is_file()):
            _refuse_key(file.read_bytes(), key, f"the skill file {skill.name}/{file.name}")
    folder, created = _new_folder(root, identity(order))
    try:
        _copy_task(order, folder)
        setups = tuple(_copy_skill(setup, folder) for setup in order.setups)
    except UserError:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    run = Run(
        folder=folder,
        identity=identity(order),
        created=created.isoformat(timespec="seconds"),
        settings=order.settings,
        prices_used=(order.settings.model.prices,),
        task_fingerprint=order.task.fingerprint,
        setups=setups,
        claude_code=order.claude_code,
        image_ids=(image_id,),
        stand_in=order.stand_in,
        plan=make_plan(order),
    )
    _save_run(run, key)
    return run


def _new_folder(root: Path, run_identity: str) -> tuple[Path, datetime]:
    created = datetime.now().astimezone()
    while True:
        folder = root / f"{created:%Y%m%d-%H%M%S}-{run_identity[:8]}"
        try:
            folder.mkdir(parents=True)
        except FileExistsError:
            created += timedelta(seconds=1)
        except OSError as error:
            raise UserError(f"Could not make the run folder {folder}: {error.strerror}") from error
        else:
            return folder, created


def _copy_task(order: Order, folder: Path) -> None:
    """Keep what scoring needs, so that the run can be scored again after its task is edited."""
    if order.task_folder is None:
        return
    settings = order.settings
    copy = folder / TASK_COPY / settings.task
    tasks.copy_task(order.task_folder, settings.problems, copy)
    if tasks.read_folder(copy, settings.problems).fingerprint != order.task.fingerprint:
        raise UserError("The task was edited while this started, so it did not start. Try again.")


def task_copy(run: Run) -> Path | None:
    """The run's own copy of its task. Runs from before there were copies have none."""
    copy = run.folder / TASK_COPY / run.settings.task
    return copy if (copy / "task.json").is_file() else None


def task_of(run: Run) -> AnyTask:
    """The task as the run had it.

    While the packaged task still gives the model the same, it is the one, so that better answers
    and checks count. After other edits, it is the run's own copy.
    """
    copy = task_copy(run)
    if copy is None:
        return tasks.load_task(run.settings.task, run.settings.problems)
    with suppress(UserError):
        packaged = tasks.load_task(run.settings.task, run.settings.problems)
        if packaged.fingerprint == run.task_fingerprint:
            return packaged
    return tasks.read_folder(copy, run.settings.problems)


def _copy_skill(setup: Setup, folder: Path) -> Setup:
    if setup.skill is None:
        return setup
    target = folder / "skills" / setup.id / setup.skill.name
    try:
        shutil.copytree(setup.skill.folder, target, symlinks=True)
    except OSError as error:
        raise UserError(f"Could not copy the skill {setup.skill.name}: {error}") from error
    return replace(setup, skill=replace(setup.skill, folder=target))


def renew(run: Run, order: Order, image_id: str, key: str) -> Run:
    prices = order.settings.model.prices
    renewed = replace(
        run,
        settings=order.settings,
        prices_used=tuple(dict.fromkeys((*run.prices_used, prices))),
        image_ids=tuple(dict.fromkeys((*run.image_ids, image_id))),
    )
    _save_run(renewed, key)
    return renewed


@contextmanager
def hold(run: Run) -> Iterator[None]:
    with (run.folder / "lock").open("w") as file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise UserError(
                "This comparison is already running in another window. "
                "Wait for it, or stop it there first."
            ) from error
        yield


def carry_out(run: Run, work: Work, only: SetupId | None = None) -> Iterator[SavedReview]:
    for planned in choose(run.plan, only):
        if not is_saved(run, planned):
            yield _do_review(run, planned, work)


def choose(plan: tuple[PlannedReview, ...], only: SetupId | None) -> tuple[PlannedReview, ...]:
    return tuple(planned for planned in plan if only in (None, planned.setup))


def _do_review(run: Run, planned: PlannedReview, work: Work) -> SavedReview:
    detail, limits = "", run.settings.limits
    for _ in range(TRIES):
        budget = min(limits.review_usd, limits.total_usd - spent(run))
        if budget <= 0:
            raise _total_limit_reached(run)
        folder = _next_attempt(run, planned)
        attempt = _attempt(run, planned, work, budget, folder)
        if attempt.outcome is Outcome.ERROR:
            detail = attempt.detail.replace(work.key, "[key]")
            continue
        if attempt.outcome is Outcome.SPENDING_LIMIT:
            if budget < limits.review_usd:
                raise _total_limit_reached(run)
            if not any(call.status == 200 for call in read_calls(folder)):
                raise _review_limit_too_low(run)
        return _save_review(run, planned, attempt, folder, work.key)
    shown = "".join(char if char.isprintable() else " " for char in detail)
    raise UserError(
        f"Number {planned.number} failed {TRIES} times, so the run stopped. "
        f"{shown or 'No reason was given.'} "
        "What is finished is saved.",
        "Run the same command to go on.",
    )


def _attempt(run: Run, planned: PlannedReview, work: Work, budget: float, folder: Path) -> Attempt:
    calls = folder / "calls.jsonl"

    def on_call(call: Call) -> None:
        line = json.dumps(asdict(call)).encode() + b"\n"
        _refuse_key(line, work.key, calls.name)
        with calls.open("ab") as file:
            file.write(line)

    setup = next(setup for setup in run.setups if setup.id == planned.setup)
    given = work.assign(planned)
    request = ReviewRequest(
        run_id=run.id,
        review_id=planned.id,
        workspace=given.workspace,
        prompt=alone.with_notice(given.prompt),
        answer_file=given.answer_file,
        skill=setup.skill,
        model=work.model,
        key=work.key,
        budget_usd=budget,
        minutes=run.settings.limits.review_minutes,
        needs_browser=given.needs_browser,
    )
    attempt = work.run_review(request, on_call)
    write_file(folder / "transcript.jsonl", attempt.transcript, work.key)
    if attempt.answer is not None:
        answer = attempt.answer.encode("utf-8", "replace")
        write_file(folder / _saved_as(given.answer_file), answer, work.key)
    return attempt


def _saved_as(answer_file: str) -> str:
    if answer_file == WHOLE_PROJECT:
        return CHANGES_FILE
    return Path(answer_file).with_suffix(".txt").name


def _save_review(
    run: Run, planned: PlannedReview, attempt: Attempt, folder: Path, key: str
) -> SavedReview:
    record = {
        **asdict(planned),
        "outcome": attempt.outcome,
        "seconds": attempt.seconds,
        "attempt": folder.name,
        "told_to_go_on": attempt.told_to_go_on,
    }
    write_file(_review_folder(run, planned) / "review.json", _json(record), key)
    return SavedReview(planned, attempt.outcome, attempt.seconds, folder, attempt.told_to_go_on)


def _total_limit_reached(run: Run) -> UserError:
    return LimitError(
        "total",
        f"The total spending limit of ${run.settings.limits.total_usd:.2f} is reached, with "
        f"{len(saved_reviews(run))} finished.",
        "To go on, raise `total` under [limits] in your "
        "settings file and run the same command again. What is finished is not repeated. "
        f"To see the results so far: {to_type('report', str(run.folder))}",
    )


def _review_limit_too_low(run: Run) -> UserError:
    return LimitError(
        "per_review",
        f"The limit of ${run.settings.limits.review_usd:g} for each one is too low for even one "
        "call to this model, so nothing could be done.",
        "Raise `per_review` under [limits] in your settings file and run the same command again.",
    )


def is_saved(run: Run, planned: PlannedReview) -> bool:
    return (_review_folder(run, planned) / "review.json").exists()


def _review_folder(run: Run, planned: PlannedReview) -> Path:
    return run.folder / "reviews" / planned.id


def _next_attempt(run: Run, planned: PlannedReview) -> Path:
    parent = _review_folder(run, planned)
    taken = [int(folder.name.removeprefix("attempt-")) for folder in parent.glob("attempt-*")]
    folder = parent / f"attempt-{max(taken, default=0) + 1}"
    folder.mkdir(parents=True)
    return folder


def spent(run: Run) -> float:
    files = (run.folder / "reviews").glob("*/attempt-*/calls.jsonl")
    return sum(call.cost_usd for file in files for call in read_calls(file.parent))


def read_calls(attempt: Path) -> tuple[Call, ...]:
    file = attempt / "calls.jsonl"
    try:
        lines = file.read_bytes().splitlines()
    except FileNotFoundError:
        return ()
    calls = [_parse_call(line) for line in lines]
    cut_short_by_a_crash = bool(calls) and calls[-1] is None
    whole = calls[:-1] if cut_short_by_a_crash else calls
    if None in whole:
        raise UserError(
            f"{file} is damaged, so what this run has spent is not known. "
            "Move the run folder away to start a new comparison."
        )
    return tuple(call for call in whole if call)


def _parse_call(line: bytes) -> Call | None:
    try:
        data = json.loads(line)
    except ValueError:
        return None
    return Call(**{**data, "usage": Usage(**data["usage"])})


def saved_reviews(run: Run) -> tuple[SavedReview, ...]:
    found = (_load_review(_review_folder(run, planned), planned) for planned in run.plan)
    return tuple(review for review in found if review)


def _load_review(folder: Path, planned: PlannedReview) -> SavedReview | None:
    file = folder / "review.json"
    if not file.exists():
        return None
    try:
        data = json.loads(file.read_bytes())
        if not re.fullmatch(r"attempt-\d+", data["attempt"]):
            raise ValueError
        outcome, seconds = Outcome(data["outcome"]), float(data["seconds"])
        told = data.get("told_to_go_on")
        if not isinstance(told, bool | None):
            raise ValueError
    except (ValueError, KeyError, TypeError) as error:
        raise UserError(f"{file} is damaged. Delete it to run that review again.") from error
    return SavedReview(planned, outcome, seconds, folder / data["attempt"], told)


def _json(data: object) -> bytes:
    return (json.dumps(data, indent=2, default=str) + "\n").encode()


def _save_run(run: Run, key: str) -> None:
    write_file(run.folder / "run.json", _json({"schema": SCHEMA, **asdict(run)}), key)


def load_run(folder: Path) -> Run:
    file = folder / "run.json"
    try:
        data = json.loads(file.read_bytes())
        if data.pop("schema") != SCHEMA:
            raise UserError(f"{file} was made by another version of openskillsbench.")
        return _parse_run(folder, data)
    except OSError as error:
        raise UserError(f"{folder} is not a run folder: it has no run.json.") from error
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise UserError(f"{file} is damaged and cannot be read.") from error


def _parse_run(folder: Path, data: dict[str, Any]) -> Run:
    parsed = {
        "folder": folder,
        "settings": _parse_settings(data["settings"]),
        "prices_used": tuple(Prices(**prices) for prices in data["prices_used"]),
        "setups": tuple(_parse_setup(folder, setup) for setup in data["setups"]),
        "image_ids": tuple(data["image_ids"]),
        "plan": tuple(PlannedReview(**planned) for planned in data["plan"]),
    }
    return Run(**{**data, **parsed})


def _parse_settings(data: dict[str, Any]) -> Settings:
    first, second = data["skills"]
    model = data["model"]
    parsed = {
        "skills": (Path(first), Path(second)),
        "model": Model(**{**model, "prices": Prices(**model["prices"])}),
        "limits": Limits(**data["limits"]),
        "problems": tuple(data.get("problems", ())),
    }
    return Settings(**{**data, **parsed})


def _parse_setup(folder: Path, data: dict[str, Any]) -> Setup:
    skill = data["skill"]
    if skill is None:
        return Setup(**data)
    copy = folder / "skills" / data["id"] / skill["name"]
    return Setup(**{**data, "skill": Skill(**{**skill, "folder": copy})})
