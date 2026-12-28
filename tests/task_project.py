"""Helpers for the tests that build a task's project and run it."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from collections.abc import Collection, Iterable
from pathlib import Path

from openskillsbench.model import Task
from openskillsbench.tasks import TASKS_FOLDER, make_workspace, read_task


def all_bugs(task_id: str) -> tuple[str, ...]:
    answers = json.loads((TASKS_FOLDER / task_id / "answers.json").read_text())
    return tuple(bug["id"] for bug in answers["bugs"])


def with_bugs(task_id: str, bugs: Collection[str]) -> Task:
    return read_task(TASKS_FOLDER / task_id, bugs)


def build(task_id: str, bugs: Collection[str], folder: Path) -> Path:
    make_workspace(with_bugs(task_id, bugs), folder)
    return folder


def git(folder: Path, *arguments: str) -> str:
    return subprocess.run(
        ["git", *arguments], cwd=folder, check=True, capture_output=True, text=True
    ).stdout


def changed_files(folder: Path) -> set[str]:
    return set(git(folder, "diff", "--name-only", "HEAD").split())


def run_project_tests(folder: Path) -> int:
    """Run the project's own tests, which must pass, and give how many there are."""
    done = subprocess.run(
        [sys.executable, "-W", "error", "-m", "unittest"],
        cwd=folder,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr
    ran = re.search(r"Ran (\d+) tests", done.stderr)
    assert ran
    return int(ran[1])


def forget(package: str) -> None:
    """Let the next import read the package from another folder."""
    for name in [name for name in sys.modules if name.partition(".")[0] == package]:
        del sys.modules[name]


def situations(bug: str, bugs: Iterable[str]) -> dict[str, tuple[set[str], bool]]:
    """The four mixes of bugs in which a proof must hold, and whether the bug is in each."""
    others = set(bugs) - {bug}
    return {
        "all": (others | {bug}, True),
        "all but this": (others, False),
        "only this": ({bug}, True),
        "none": (set(), False),
    }
