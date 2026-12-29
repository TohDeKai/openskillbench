"""The files of a project, and the git repository that the agent works in."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path, PurePath

from openskillsbench.model import UserError

_COMMIT_DATE = "2026-03-02T09:00:00+00:00"
_AUTHOR = ("Sam Rivera", "sam@example.com")


def read_tree(root: Path) -> dict[str, bytes]:
    """Every file below this folder, by its path in it. Hidden ones and Python's cache are not."""
    paths = {path.relative_to(root): path for path in root.rglob("*") if path.is_file()}
    return {name.as_posix(): paths[name].read_bytes() for name in sorted(paths) if is_kept(name)}


def is_kept(path: PurePath) -> bool:
    return not any(part.startswith(".") or part == "__pycache__" for part in path.parts)


def start(folder: Path, files: dict[str, bytes], message: str) -> None:
    """Make a repository in this empty folder, with these files committed."""
    folder.mkdir(parents=True, exist_ok=True)
    if any(folder.iterdir()):
        raise UserError(f"{folder} must be empty before a task is copied into it.")
    _git(folder, "init", "--quiet", "--template=", "--object-format=sha1", "--initial-branch=main")
    stage(folder, files)
    _git(folder, "commit", "--quiet", "--message", message, date=_COMMIT_DATE)


def stage(folder: Path, files: dict[str, bytes]) -> None:
    for name, content in files.items():
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        target.chmod(0o644)
    _git(folder, "add", "--all", "--force")


def _git(folder: Path, *arguments: str, date: str = "") -> None:
    name, email = _AUTHOR
    environment = {
        "PATH": os.environ.get("PATH", os.defpath),
        # Git reads ignore and attribute files from the home folder even without a config file.
        "HOME": str(folder),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_ATTR_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": name,
        "GIT_AUTHOR_EMAIL": email,
        "GIT_AUTHOR_DATE": date,
        "GIT_COMMITTER_NAME": name,
        "GIT_COMMITTER_EMAIL": email,
        "GIT_COMMITTER_DATE": date,
    }
    try:
        subprocess.run(
            ["git", *arguments], cwd=folder, env=environment, check=True, capture_output=True
        )
    except FileNotFoundError as error:
        raise UserError("Git is not installed. Install it, then try again.") from error
    except subprocess.CalledProcessError as error:
        reason = error.stderr.decode(errors="replace").strip()
        raise UserError(f"Git could not set up the task: {reason}") from error
