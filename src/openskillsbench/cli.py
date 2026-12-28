"""The commands: compare two skills, rebuild a results page, and download problems."""

from __future__ import annotations

import argparse
import os
import shlex
import sys
import webbrowser
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from openskillsbench import runs, sandbox
from openskillsbench.model import (
    AnyTask,
    Model,
    Outcome,
    Prices,
    ProblemSet,
    Settings,
    SetupId,
    Task,
    Usage,
    UserError,
)
from openskillsbench.problems.judge import judge_saved
from openskillsbench.problems.source import download
from openskillsbench.problems.summary import can_be_clear
from openskillsbench.report import write_results
from openskillsbench.results import duration, make_setups, money
from openskillsbench.settings import load_settings
from openskillsbench.skills import check_skill
from openskillsbench.standin import stand_in
from openskillsbench.summary import BUGS_TO_COMPARE
from openskillsbench.tasks import hand_out, load_task, source_of, task_folder

RUNS_FOLDER = Path("runs")
STAND_IN_ADDRESS = "stand-in"
LOW_GUESS = Usage(cache_write=50_000, cache_read=400_000, output=5_000)
HIGH_GUESS = Usage(cache_write=150_000, cache_read=2_250_000, output=20_000)
LOW_PROBLEM_GUESS = Usage(cache_write=20_000, cache_read=60_000, output=6_000)
HIGH_PROBLEM_GUESS = Usage(cache_write=60_000, cache_read=500_000, output=45_000)
STOPPED_BY_USER = 130


def main(arguments: Sequence[str] | None = None) -> int:
    given = list(sys.argv[1:] if arguments is None else arguments)
    options = _parser().parse_args(given)
    try:
        if options.command == "report":
            return _report(options.run_folder)
        if options.command == "download":
            return _download(options.task)
        return _compare(options, shlex.join(["openskillsbench", *given]))
    except UserError as error:
        print(error, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nStopped. Nothing was started.", file=sys.stderr)
        return STOPPED_BY_USER


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="openskillsbench", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    compare = commands.add_parser(
        "compare",
        help="compare two skills and no skill on one task",
        description="Results go in the folder `runs` where you start this. "
        "Start it again there to go on with a comparison that was stopped.",
    )
    compare.add_argument("settings", type=Path, help="the settings file, such as deepseek.toml")
    compare.add_argument(
        "--stand-in", action="store_true", help="use a free made-up model: no key, nothing spent"
    )
    compare.add_argument(
        "--no-skill-only",
        action="store_const",
        const="none",
        help="do only the part without a skill, to see cheaply how hard the task is; "
        "start again without this to do the rest",
    )
    compare.add_argument("--yes", action="store_true", help="start without asking")
    compare.add_argument("--no-open", action="store_true", help="do not open the results page")
    report = commands.add_parser(
        "report", help="score what is saved again and rebuild the results page, free"
    )
    report.add_argument("run_folder", type=Path, help="a folder inside `runs`")
    download = commands.add_parser("download", help="get the problems that a task needs, free")
    download.add_argument("task", help="the task, such as hard-problems")
    return parser


def _report(folder: Path) -> int:
    run = runs.load_run(folder)
    task = load_task(run.settings.task, run.settings.problems)
    print(f"Results: {write_results(run, task)}")
    return 0


def _download(task_id: str) -> int:
    source = source_of(task_folder(task_id))
    if source is None:
        raise UserError(f"The task {task_id!r} needs no download.")
    print(f"Getting {source.megabytes} from {source.address}")
    print(f"Saved as {download(source)}")
    return 0


def _compare(options: argparse.Namespace, command: str) -> int:
    settings = load_settings(options.settings)
    skills = (check_skill(settings.skills[0]), check_skill(settings.skills[1]))
    task = load_task(settings.task, settings.problems)
    if not options.no_skill_only:
        _check_ready(task, settings.runs)
    sandbox.check_docker()
    with _connect(settings, task, options.stand_in) as (model, key):
        recorded = replace(model, address=STAND_IN_ADDRESS) if options.stand_in else model
        order = runs.Order(
            settings=replace(settings, model=recorded),
            setups=make_setups(skills),
            task=task,
            claude_code=sandbox.CLAUDE_CODE_VERSION,
            stand_in=options.stand_in,
        )
        found = runs.find_unfinished(RUNS_FOLDER, order)
        print(_what_will_run(order, found, options.no_skill_only))
        if not (options.yes or _agreed()):
            print("Nothing was started.")
            return 0
        print("Preparing the sandbox. The first time takes a few minutes.")
        image = sandbox.ensure_image()
        run = found or runs.create_run(RUNS_FOLDER, order, image, key)
        with runs.hold(run):
            run = runs.renew(run, order, image, key)
            try:
                _do_reviews(run, task, model, key, options.no_skill_only)
            except KeyboardInterrupt:
                message = f"\nStopped. What is finished is saved. To go on:\n  {command}"
                print(message, file=sys.stderr)
                sandbox.remove_leftovers(run.id)
                return STOPPED_BY_USER
            page = write_results(run, task, key)
    print(f"\nResults: {page}")
    if not options.no_open:
        webbrowser.open(page.resolve().as_uri())
    return 0


def _check_ready(task: AnyTask, times: int) -> None:
    """Refuse a comparison that could give no answer."""
    not_ready = f"The task {task.id!r} is not ready to compare skills."
    if isinstance(task, Task):
        if len(task.bugs) != BUGS_TO_COMPARE:
            raise UserError(
                f"{not_ready} It holds {len(task.bugs)} bugs, so that you can measure how hard "
                f"each one is. A comparison needs {BUGS_TO_COMPARE}. "
                "Add --no-skill-only to measure them."
            )
        return
    size = len(task.problems)
    if not task.is_chosen:
        raise UserError(
            f"{not_ready} It holds {size} problems, and the model may solve most of them without "
            "help. Add --no-skill-only to see which ones it fails. The results page then shows "
            "how to choose those."
        )
    if not can_be_clear(size, times):
        raise UserError(
            f"With {size} problems and runs = {times}, even a skill that solves everything would "
            "be too close to call. Choose more problems, or raise `runs` in your settings file."
        )


@contextmanager
def _connect(settings: Settings, task: AnyTask, use_stand_in: bool) -> Iterator[tuple[Model, str]]:
    if use_stand_in:
        with stand_in(task, settings.model.prices) as made_up:
            yield made_up
        return
    key = os.environ.get(settings.model.key_variable, "").strip()
    if not key:
        raise UserError(
            f"The environment variable {settings.model.key_variable} is not set. "
            "Put your API key in it, or add --stand-in to try this for free."
        )
    yield settings.model, key


def _do_reviews(run: runs.Run, task: AnyTask, model: Model, key: str, only: SetupId | None) -> None:
    sandbox.remove_leftovers(run.id)
    labels = {setup.id: setup.label for setup in run.setups}
    wanted = runs.choose(run.plan, only)
    already = sum(saved.planned in wanted for saved in runs.saved_reviews(run))
    made_up = " (made up)" if run.stand_in else ""
    with TemporaryDirectory(prefix="openskillsbench-") as folder:
        work = runs.Work(hand_out(task, Path(folder)), model, key, sandbox.run_review)
        for done, saved in enumerate(runs.carry_out(run, work, only), start=already + 1):
            problem = ""
            if isinstance(task, ProblemSet):
                result = judge_saved(task, saved, run.id, key).result
                problem = f"{saved.planned.problem}: {result}  "
            cost = sum(call.cost_usd for call in runs.read_calls(saved.folder))
            ended = "" if saved.outcome is Outcome.FINISHED else f"  (stopped: {saved.outcome})"
            print(
                f"{done:>2} of {len(wanted)}  {labels[saved.planned.setup]}  {problem}"
                f"{duration(saved.seconds)}  {money(cost)}  "
                f"total {money(runs.spent(run))}{made_up}{ended}",
                flush=True,
            )


def _agreed() -> bool:
    if not sys.stdin.isatty():
        raise UserError("There is no terminal to ask in. Add --yes to start without asking.")
    try:
        return input("Start? [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def _what_will_run(order: runs.Order, found: runs.Run | None, only: SetupId | None) -> str:
    settings, limits = order.settings, order.settings.limits
    wanted = runs.choose(runs.make_plan(order), only)
    saved = {review.planned for review in runs.saved_reviews(found)} if found else set()
    done = len(saved.intersection(wanted))
    left = len(wanted) - done
    is_set = isinstance(order.task, ProblemSet)
    each = "only those without a skill" if only else f"{settings.runs} for each setup"
    if is_set and not only:
        each = f"{settings.runs} for each problem and setup"
    where = "" if order.stand_in else f" at {settings.model.address}"
    lines = [
        f"Task      {order.task.title}",
        f"Setups    {', '.join(setup.label for setup in order.setups)}",
        f"Model     {settings.model.name}{where}",
        f"{'Tries' if is_set else 'Reviews':<9} {left} to do, {done} already done, {each}",
    ]
    if order.stand_in:
        lines.append("Cost      Nothing is spent: this uses a stand-in model, not a real one.")
        lines.append("          All results and costs it shows are made up.")
    else:
        guesses = (LOW_PROBLEM_GUESS, HIGH_PROBLEM_GUESS) if is_set else (LOW_GUESS, HIGH_GUESS)
        low, high = (left * _cost(guess, settings.model.prices) for guess in guesses)
        lines.append(f"Cost      {money(low)} to {money(high)} for what is to do. This is a guess.")
    spent = f", {money(runs.spent(found))} used so far" if found else ""
    lines.append(
        f"Limits    {money(limits.total_usd)} in total{spent}; "
        f"{money(limits.review_usd)} and {limits.review_minutes:g} minutes for each one"
    )
    if found:
        lines.append(f"Going on with {found.folder}")
    return "\n".join(lines)


def _cost(usage: Usage, prices: Prices) -> float:
    return (
        usage.input * prices.input
        + usage.cache_write * prices.cache_write
        + usage.cache_read * prices.cache_read
        + usage.output * prices.output
    ) / 1_000_000
