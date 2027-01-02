from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Collection
from enum import StrEnum
from functools import partial
from itertools import permutations
from pathlib import Path
from typing import Any

from openskillsbench import designs, fixes, repository
from openskillsbench.model import (
    AnyTask,
    Assignment,
    BriefSet,
    CaseSet,
    Place,
    Planted,
    PlannedReview,
    ProblemSet,
    Task,
    UserError,
)
from openskillsbench.problems import assignment, read_problem_set
from openskillsbench.problems.source import Source

TASKS_FOLDER = Path(__file__).parent
MIN_LINES_BETWEEN_BUGS = 4


class Kind(StrEnum):
    BUGS = "bugs"
    FIXES = "fixes"
    PROBLEMS = "problems"
    DESIGNS = "designs"


def known_tasks() -> tuple[str, ...]:
    return tuple(sorted(path.parent.name for path in TASKS_FOLDER.glob("*/task.json")))


def kind_of(task_id: str) -> Kind:
    """What a task is about. It reads little, and needs no download."""
    return kind_in(task_folder(task_id))


def kind_in(folder: Path) -> Kind:
    """What the task in this folder is about: a packaged task, or a run's own copy of one."""
    about = _read_object(folder / "task.json")
    if "source" in about:
        return Kind.PROBLEMS
    if "cases" in about:
        return Kind.FIXES
    return Kind.DESIGNS if "briefs" in about else Kind.BUGS


def title_of(task_id: str) -> str:
    return str(_read_object(task_folder(task_id) / "task.json").get("title", task_id))


def task_folder(task_id: str) -> Path:
    known = known_tasks()
    if task_id not in known:
        raise UserError(f"There is no task called {task_id!r}. Choose one of: {', '.join(known)}.")
    return TASKS_FOLDER / task_id


def load_task(task_id: str, problems: Collection[str] = ()) -> AnyTask:
    return read_folder(task_folder(task_id), problems)


def read_folder(folder: Path, problems: Collection[str] = ()) -> AnyTask:
    """Read the task in this folder. It is named after the folder."""
    kind = kind_in(folder)
    if kind is Kind.PROBLEMS:
        return read_problem_set(folder, problems)
    if kind is Kind.DESIGNS:
        return designs.read_briefs(folder, problems)
    if kind is Kind.FIXES:
        return fixes.read_cases(folder, problems)
    if problems:
        raise UserError(
            f"The task {folder.name!r} has no problems to choose, so leave `problems` out."
        )
    return read_task(folder)


def copy_task(folder: Path, problems: Collection[str], target: Path) -> None:
    """Copy what scoring and the results need, for the chosen parts only.

    A downloaded file stays out. The copied task.json names it by its fingerprint, and says which
    of its problems the task takes.
    """
    try:
        about = _read_object(folder / "task.json")
        files = _files_to_copy(folder, kind_in(folder), about, problems)
        for name, data in files.items():
            (target / name).parent.mkdir(parents=True, exist_ok=True)
            (target / name).write_bytes(data)
    except (OSError, KeyError, TypeError) as error:
        raise UserError(f"The task in {folder} could not be copied: {error}.") from error


def _files_to_copy(
    folder: Path, kind: Kind, about: dict[str, Any], chosen: Collection[str]
) -> dict[str, bytes]:
    """Each file to copy, by its path in the copy."""
    if kind is Kind.DESIGNS:
        briefs = _only(about["briefs"], chosen)
        texts = _files(folder, [f"briefs/{it['id']}.md" for it in briefs])
        return {"task.json": _json({**about, "briefs": briefs}), **texts}
    if kind is Kind.FIXES:
        cases = _only(about["cases"], chosen)
        files = {"task.json": _json({**about, "cases": cases})}
        for name in (f"cases/{it['id']}" for it in cases):
            files |= _files(folder, [f"{name}/checks.py"]) | _tree(folder, f"{name}/project")
        return files
    if kind is Kind.BUGS:
        plain = _files(folder, ["task.json", "answers.json"])
        return plain | _tree(folder, "before") | _tree(folder, "change")
    return _files(folder, ["task.json"])


def _files(folder: Path, names: list[str]) -> dict[str, bytes]:
    return {name: (folder / name).read_bytes() for name in names}


def _tree(folder: Path, name: str) -> dict[str, bytes]:
    return {f"{name}/{path}": data for path, data in repository.read_tree(folder / name).items()}


def _only(items: list[dict[str, Any]], chosen: Collection[str]) -> list[dict[str, Any]]:
    return [item for item in items if not chosen or item["id"] in chosen]


def _json(data: dict[str, Any]) -> bytes:
    return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode()


def source_of(folder: Path) -> Source | None:
    """Where the problems of this task are downloaded from, if it is about problems."""
    about = _read_object(folder / "task.json")
    return Source(**about["source"]) if "source" in about else None


def hand_out(task: AnyTask, folder: Path) -> Callable[[PlannedReview], Assignment]:
    """Say what the agent gets for each planned review. Workspaces are made in this folder."""
    if isinstance(task, ProblemSet):
        return partial(assignment, task, folder)
    if isinstance(task, BriefSet):
        return partial(designs.assignment, task, folder)
    if isinstance(task, CaseSet):
        return partial(fixes.assignment, task, folder)
    make_workspace(task, folder)
    same = Assignment(task.prompt, folder, "findings.json")
    return lambda planned: same


def read_task(folder: Path, planted: Collection[str] | None = None) -> Task:
    """Read a task with the bugs that its answers name as planted, or with the ones given here."""
    about = _read_object(folder / "task.json")
    answers = _read_object(folder / "answers.json")
    try:
        title, prompt, commit = (_text(about, name) for name in ("title", "prompt", "commit"))
        chosen = _chosen(answers, planted)
        project = _finished(folder, chosen)
        bugs = tuple(_planted(item, project) for item in chosen)
        look_alikes = tuple(_planted(item, project) for item in answers["look_alikes"])
    except (KeyError, TypeError, ValueError) as error:
        raise UserError(f"The task in {folder} has a missing or wrong value: {error}.") from error
    _check_answers(folder, bugs, look_alikes)
    return Task(
        id=folder.name,
        title=title,
        folder=folder,
        prompt=prompt,
        bugs=bugs,
        look_alikes=look_alikes,
        fingerprint=_fingerprint(folder, prompt, commit, project),
    )


def make_workspace(task: Task, folder: Path) -> None:
    answers = _read_object(task.folder / "answers.json")
    after = _finished(task.folder, _chosen(answers, [bug.id for bug in task.bugs]))
    message = _text(_read_object(task.folder / "task.json"), "commit")
    repository.start(folder, repository.read_tree(task.folder / "before"), message)
    # The change stays staged because `git diff HEAD` leaves out new files that are not.
    repository.stage(folder, after)


def _chosen(answers: dict[str, Any], planted: Collection[str] | None) -> list[dict[str, Any]]:
    bugs = {_text(item, "id"): item for item in answers["bugs"]}
    wanted = answers.get("planted", list(bugs)) if planted is None else planted
    if unknown := set(wanted) - bugs.keys():
        raise ValueError(f"there is no bug called {', '.join(sorted(unknown))}")
    return [item for name, item in bugs.items() if name in wanted]


def _finished(folder: Path, bugs: list[dict[str, Any]]) -> dict[str, bytes]:
    """The project with the change, and with these bugs in it."""
    files = repository.read_tree(folder / "before") | repository.read_tree(folder / "change")
    for bug in bugs:
        for edit in bug["edits"]:
            name = _text(edit, "file")
            lines = _lines(files, name)
            at = _find(lines, edit["right"], name)
            lines[at : at + len(edit["right"])] = edit["wrong"]
            files[name] = "".join(f"{line}\n" for line in lines).encode()
    return files


def _lines(files: dict[str, bytes], name: str) -> list[str]:
    if name not in files:
        raise ValueError(f"there is no file {name}")
    return files[name].decode().splitlines()


def _find(lines: list[str], wanted: list[str], name: str) -> int:
    size = len(wanted)
    found = [at for at in range(len(lines) - size + 1) if lines[at : at + size] == wanted]
    if not size or len(found) != 1:
        raise ValueError(f"{name} holds these lines {len(found)} times, not once: {wanted}")
    return found[0]


def _fingerprint(folder: Path, prompt: str, commit: str, project: dict[str, bytes]) -> str:
    """Cover what the model gets to see, so that better answers can score a saved run again."""
    parts = {"prompt": prompt.encode(), "commit": commit.encode()}
    for tree, files in (("before", repository.read_tree(folder / "before")), ("after", project)):
        parts |= {f"{tree}/{name}": data for name, data in files.items()}
    digests = {name: hashlib.sha256(data).hexdigest() for name, data in parts.items()}
    return hashlib.sha256(json.dumps(digests, sort_keys=True).encode()).hexdigest()


def _read_object(path: Path) -> dict[str, Any]:
    try:
        content = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise UserError(f"{path} cannot be read: {error}") from error
    if not isinstance(content, dict):
        raise UserError(f"{path} must hold a JSON object.")
    return content


def _planted(item: dict[str, Any], project: dict[str, bytes]) -> Planted:
    """Without places of its own, a bug is found on the lines that its edits put in."""
    where = item.get("places") or [
        {"file": edit["file"], "lines": edit["wrong"]} for edit in item["edits"]
    ]
    places = tuple(_place(place, project) for place in where)
    return Planted(_text(item, "id"), _text(item, "title"), _text(item, "why"), places)


def _place(item: dict[str, Any], project: dict[str, bytes]) -> Place:
    name = _text(item, "file")
    first = _find(_lines(project, name), item["lines"], name) + 1
    return Place(name, first, first + len(item["lines"]) - 1)


def _text(item: dict[str, Any], name: str) -> str:
    value = item[name]
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be text")
    return value


def _check_answers(
    folder: Path, bugs: tuple[Planted, ...], look_alikes: tuple[Planted, ...]
) -> None:
    planted = bugs + look_alikes
    if len({item.id for item in planted}) != len(planted):
        raise UserError(f"The answers in {folder} use the same id twice.")
    # Bugs may share a spot, but the first place of each must be its own.
    for one, other in permutations(bugs, 2):
        if any(_too_close(one.places[0], place) for place in other.places):
            raise UserError(f"{one.id} and {other.id} are too close together to tell apart.")


def _too_close(a: Place, b: Place) -> bool:
    gap = max(a.first, b.first) - min(a.last, b.last)
    return a.file == b.file and gap < MIN_LINES_BETWEEN_BUGS
