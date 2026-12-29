"""Bugs that people reported: reading the cases, and setting one up for the agent."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Collection
from pathlib import Path
from typing import Any

from openskillsbench import repository
from openskillsbench.model import (
    WHOLE_PROJECT,
    Assignment,
    Case,
    CaseSet,
    PlannedReview,
    UserError,
)

CASE_ID = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
PROMPT = """\
Something is wrong in this project: “{title}”. `report.md` holds the report.

Find the cause and fix it in the files of the project. `README.md` says how everything has to \
work. Keep the names and arguments that it shows, because other code uses them. The project runs \
on Python 3.11 with the standard library only, and `python3 -m unittest` runs its tests.

Your fix will be checked with tests that you do not have. They try out what was reported, and \
everything else that `README.md` says.

The work is done when your fix is saved in the files of the project.
"""


def read_cases(folder: Path, chosen: Collection[str] = ()) -> CaseSet:
    """Read all cases of this task, or only the chosen ones."""
    try:
        about = json.loads((folder / "task.json").read_text("utf-8"))
        title = str(about["title"])
        known = {item["id"]: _case(folder / "cases", item) for item in about["cases"]}
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise UserError(f"The task in {folder} cannot be read: {error}.") from error
    if unknown := sorted(set(chosen) - known.keys()):
        raise UserError(f"The task {folder.name!r} has no problem called {', '.join(unknown)}.")
    cases = tuple(case for name, case in known.items() if not chosen or name in chosen)
    return CaseSet(folder.name, title, cases, bool(chosen), _fingerprint(cases))


def _case(folder: Path, item: dict[str, Any]) -> Case:
    name = str(item["id"])
    if not CASE_ID.fullmatch(name):
        raise ValueError(f"{name!r} is not allowed as a name")
    title, _, _ = (folder / name / "project" / "report.md").read_text("utf-8").partition("\n")
    about = (title.removeprefix("# "), str(item["group"]), str(item["cause"]))
    return Case(name, *about, folder / name)


def assignment(task: CaseSet, folder: Path, planned: PlannedReview) -> Assignment:
    """Set up a case in its own folder inside this one, unless it is there already."""
    case = next(case for case in task.problems if case.id == planned.problem)
    workspace = folder / case.id
    if not workspace.exists():
        repository.start(workspace, project_of(case), "Add the project")
    return Assignment(prompt_for(case), workspace, WHOLE_PROJECT)


def prompt_for(case: Case) -> str:
    return PROMPT.format(title=case.title)


def project_of(case: Case) -> dict[str, bytes]:
    """The files of the project as the agent gets them, with the bug."""
    return repository.read_tree(case.folder / "project")


def _fingerprint(cases: tuple[Case, ...]) -> str:
    """Cover what the model gets to see, so that better checks can judge a saved run again."""
    seen = [
        [case.id, case.title, {name: _digest(data) for name, data in project_of(case).items()}]
        for case in cases
    ]
    return _digest(json.dumps([PROMPT, seen], sort_keys=True).encode())


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
