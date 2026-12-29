"""What is already on this computer: skills to choose from, and past comparisons."""

from __future__ import annotations

import json
import textwrap
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from openskillsbench import runs
from openskillsbench.designs.choices import load_choices
from openskillsbench.model import UserError
from openskillsbench.skills import description_of
from openskillsbench.tasks import Kind, kind_of, known_tasks, load_task

# Where agents keep the skills that people installed by hand, below the home folder.
PLACES = (
    (".claude/skills", "Claude Code"),
    (".agents/skills", "Agents"),
    (".codex/skills", "Codex"),
    (".codex/skills/.system", "Codex"),
)
PLUGINS = ".claude/plugins/installed_plugins.json"
# More than fits on the line it is shown on, and less than the whole of a long one.
MAX_ABOUT = 120


@dataclass(frozen=True, slots=True)
class InstalledSkill:
    label: str
    folder: Path
    about: str = ""


def installed_skills(home: Path) -> tuple[InstalledSkill, ...]:
    """Skills by a name that people know. If two share a name and a place, the first one counts."""
    found: dict[str, Path] = {}
    for parent, place in (*((home / name, place) for name, place in PLACES), *_plugins(home)):
        for file in sorted(parent.glob("*/SKILL.md")):
            found.setdefault(f"{file.parent.name} ({place})", file.parent)
    return tuple(
        InstalledSkill(label, found[label], _about(found[label]))
        for label in sorted(found, key=str.lower)
    )


def _about(folder: Path) -> str:
    return textwrap.shorten(description_of(folder), MAX_ABOUT, placeholder="…")


def _plugins(home: Path) -> Iterator[tuple[Path, str]]:
    """Only installed versions. The folders beside them hold old ones and whole shops."""
    try:
        plugins = json.loads((home / PLUGINS).read_bytes())["plugins"]
        installed = [
            (Path(copy["installPath"]) / "skills", f"{name.partition('@')[0]} plugin")
            for name, copies in plugins.items()
            for copy in copies
        ]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return  # The list belongs to Claude Code. A skill can still be given by its folder.
    yield from installed


class Standing(StrEnum):
    UNFINISHED = "unfinished"
    # Its task is not the same any more. More tries would not be comparable with the first ones.
    CHANGED = "changed"
    TO_RANK = "to rank"
    FINISHED = "finished"
    # It is damaged, or another version made it. Its results page may still open.
    UNREADABLE = "unreadable"


@dataclass(frozen=True, slots=True)
class PastRun:
    folder: Path
    standing: Standing
    run: runs.Run | None = None
    done: int = 0
    spent_usd: float = 0.0
    answer: str = ""
    problem: str = ""

    @property
    def id(self) -> str:
        return self.folder.name

    @property
    def page(self) -> Path:
        return self.folder / "results.html"


def past_runs(root: Path) -> tuple[PastRun, ...]:
    """Every comparison saved in this folder, the newest first."""
    folders = sorted((file.parent for file in root.glob("*/run.json")), reverse=True)
    return tuple(_past_run(folder) for folder in folders)


def _past_run(folder: Path) -> PastRun:
    try:
        run = runs.load_run(folder)
        done, spent = len(runs.saved_reviews(run)), runs.spent(run)
        standing = _standing(run, done)
    except UserError as error:
        return PastRun(folder, Standing.UNREADABLE, problem=str(error))
    answer = _answer(folder) if standing is Standing.FINISHED else ""
    return PastRun(folder, standing, run, done, spent, answer)


def _standing(run: runs.Run, done: int) -> Standing:
    task = run.settings.task
    has_designs = task in known_tasks() and kind_of(task) is Kind.DESIGNS
    if done < len(run.plan):
        standing = Standing.UNFINISHED
    elif has_designs and not load_choices(run).is_revealed:
        standing = Standing.TO_RANK
    else:
        return Standing.FINISHED
    return Standing.CHANGED if is_changed(run) else standing


def is_changed(run: runs.Run) -> bool:
    """Whether the task was edited after this run began."""
    task = run.settings.task
    if task in known_tasks() and kind_of(task) is Kind.PROBLEMS:
        return False  # To know, it would read 134 MB for every look at the list.
    try:
        return load_task(task, run.settings.problems).fingerprint != run.task_fingerprint
    except UserError:
        return True  # The task or one of its briefs is gone.


def _answer(folder: Path) -> str:
    """The first sentence of the saved results. Without it, the results page still says it."""
    try:
        said = json.loads((folder / "results.json").read_bytes())["answer"][0]
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return ""
    return said if isinstance(said, str) else ""
