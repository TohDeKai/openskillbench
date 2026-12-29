"""Builds a case of the bug reports with one of its known fixes, and says what that changed."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from openskillsbench import repository
from openskillsbench.docker import FolderCopy
from openskillsbench.fixes import changes
from openskillsbench.tasks import TASKS_FOLDER

CASES = TASKS_FOLDER / "bug-reports" / "cases"


def case_ids() -> list[str]:
    return sorted(path.name for path in CASES.iterdir() if path.is_dir())


def fixes(case: str, kind: str) -> list[str]:
    """The names of the known fixes of this kind: `right` or `wrong`."""
    return sorted(path.stem for path in (CASES / case / "fixes").glob(f"{kind}*.patch"))


def build(case: str, fix: str, folder: Path) -> Path:
    """The project of this case, with this fix or with none."""
    ignored = shutil.ignore_patterns("__pycache__")
    shutil.copytree(CASES / case / "project", folder, ignore=ignored)
    if fix:
        apply(folder, (CASES / case / "fixes" / f"{fix}.patch").read_bytes())
    return folder


def apply(folder: Path, patch: bytes) -> None:
    # Without a repository of its own, git would look for one above this folder.
    subprocess.run(["git", "init", "--quiet"], cwd=folder, check=True)
    subprocess.run(["git", "apply", "-"], cwd=folder, check=True, input=patch)
    shutil.rmtree(folder / ".git")


def what_changed(case: str, fix: str, folder: Path) -> changes.Changes:
    """The same that a sandbox saves when an agent makes this fix."""
    before = repository.read_tree(CASES / case / "project")
    after = repository.read_tree(build(case, fix, folder))
    return changes.find(before, FolderCopy(after, frozenset(after), is_whole=True))
