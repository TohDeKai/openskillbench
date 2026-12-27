"""The review tasks, and the git repository each review starts from.

A task is a folder with `task.json`, `answers.json` and two project trees, `before` and `after`.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from itertools import combinations
from pathlib import Path
from typing import Any

from openskillsbench.model import Place, Planted, Task, UserError

TASKS_FOLDER = Path(__file__).parent
MIN_LINES_BETWEEN_BUGS = 4

_COMMITS = (
    ("main", "before", "Add the order service", "2026-03-02T09:00:00+00:00"),
    ("refunds", "after", "Add refunds for shipped orders", "2026-03-09T15:30:00+00:00"),
)
_AUTHOR = ("Sam Rivera", "sam@example.com")


def load_task(task_id: str) -> Task:
    known = sorted(path.parent.name for path in TASKS_FOLDER.glob("*/task.json"))
    if task_id not in known:
        raise UserError(f"There is no task called {task_id!r}. Choose one of: {', '.join(known)}.")
    return read_task(TASKS_FOLDER / task_id)


def read_task(folder: Path) -> Task:
    """Read and check one task folder."""
    about = _read_object(folder / "task.json")
    answers = _read_object(folder / "answers.json")
    try:
        title, prompt = _text(about, "title"), _text(about, "prompt")
        bugs = tuple(_planted(item) for item in answers["bugs"])
        look_alikes = tuple(_planted(item) for item in answers["look_alikes"])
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
        fingerprint=_fingerprint(folder, prompt),
    )


def make_workspace(task: Task, folder: Path) -> None:
    """Fill an empty folder with a git repository that has the change checked out.

    The same task always gives the same commit hashes, whatever git settings the user has.
    """
    folder.mkdir(parents=True, exist_ok=True)
    if any(folder.iterdir()):
        raise UserError(f"{folder} must be empty before a task is copied into it.")
    _git(folder, "init", "--quiet", "--template=", "--object-format=sha1", "--initial-branch=main")
    present: dict[str, bytes] = {}
    for branch, tree, message, date in _COMMITS:
        if branch != "main":
            _git(folder, "checkout", "--quiet", "-b", branch)
        files = _tree_files(task.folder / tree)
        for name in present.keys() - files.keys():
            (folder / name).unlink()
        for name, content in files.items():
            target = folder / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
            target.chmod(0o644)
        present = files
        _git(folder, "add", "--all", "--force")
        _git(folder, "commit", "--quiet", "--message", message, date=date)


def _tree_files(root: Path) -> dict[str, bytes]:
    """Every project file by its path, without caches and hidden files that tools leave behind."""
    paths = {path.relative_to(root): path for path in root.rglob("*") if path.is_file()}
    return {
        name.as_posix(): paths[name].read_bytes()
        for name in sorted(paths)
        if not any(part.startswith(".") or part == "__pycache__" for part in name.parts)
    }


def _fingerprint(folder: Path, prompt: str) -> str:
    parts = {"prompt": prompt.encode(), "answers": (folder / "answers.json").read_bytes()}
    for tree in ("before", "after"):
        parts |= {f"{tree}/{name}": data for name, data in _tree_files(folder / tree).items()}
    digests = {name: hashlib.sha256(data).hexdigest() for name, data in parts.items()}
    return hashlib.sha256(json.dumps(digests, sort_keys=True).encode()).hexdigest()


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


def _read_object(path: Path) -> dict[str, Any]:
    try:
        content = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise UserError(f"{path} cannot be read: {error}") from error
    if not isinstance(content, dict):
        raise UserError(f"{path} must hold a JSON object.")
    return content


def _planted(item: dict[str, Any]) -> Planted:
    places = tuple(_place(place) for place in item["places"])
    if not places:
        raise ValueError(f"{item['id']} has no places")
    return Planted(_text(item, "id"), _text(item, "title"), _text(item, "why"), places)


def _place(item: dict[str, Any]) -> Place:
    first, last = item["first"], item["last"]
    if type(first) is not int or type(last) is not int or not 1 <= first <= last:
        raise ValueError(f"lines {first} to {last} are not a range")
    return Place(_text(item, "file"), first, last)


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
    files = _tree_files(folder / "after")
    for item in planted:
        for place in item.places:
            if place.last > len(files.get(place.file, b"").splitlines()):
                raise UserError(f"{item.id} points at {place.file}:{place.last}, which is missing.")
    for one, other in combinations(bugs, 2):
        if any(_too_close(a, b) for a in one.places for b in other.places):
            raise UserError(f"{one.id} and {other.id} are too close together to tell apart.")


def _too_close(a: Place, b: Place) -> bool:
    gap = max(a.first, b.first) - min(a.last, b.last)
    return a.file == b.file and gap < MIN_LINES_BETWEEN_BUGS
