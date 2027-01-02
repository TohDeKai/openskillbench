"""What is already on this computer: skills to choose from, and past comparisons."""

from __future__ import annotations

import json
import textwrap
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from openskillsbench import runs
from openskillsbench.app.fit import kinds_of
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
# The Claude app on a Mac has a place of its own, with folders for each account in it.
CLAUDE_APP = "Library/Application Support/Claude/local-agent-mode-sessions"
# More than fits on the line it is shown on, and less than the whole of a long one.
MAX_ABOUT = 120


@dataclass(frozen=True, slots=True)
class InstalledSkill:
    label: str
    folder: Path
    about: str = ""
    # The kinds of task that its name or description seems to be about.
    kinds: frozenset[Kind] = frozenset()


def installed_skills(home: Path) -> tuple[InstalledSkill, ...]:
    """Skills by a name that people know. If two share a name and a place, the first one counts."""
    found: dict[str, Path] = {}
    by_hand = ((home / name, place) for name, place in PLACES)
    for parent, place in (*by_hand, *_plugins(home), *_uploads(home)):
        for file in sorted(parent.glob("*/SKILL.md")):
            found.setdefault(f"{file.parent.name} ({place})", file.parent)
    for folder, plugin in _app_plugins(home):
        for file in (folder / "SKILL.md", *sorted(folder.glob("skills/*/SKILL.md"))):
            # Some plugins are one skill, without a folder for it.
            name = plugin if file.parent == folder else file.parent.name
            if file.is_file():
                found.setdefault(f"{name} ({plugin} plugin)", file.parent)
    return tuple(_skill(label, found[label]) for label in sorted(found, key=str.lower))


def _skill(label: str, folder: Path) -> InstalledSkill:
    description, name = description_of(folder), label.rpartition(" (")[0]
    about = textwrap.shorten(description, MAX_ABOUT, placeholder="…")
    return InstalledSkill(label, folder, about, kinds_of(name, description))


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


def _uploads(home: Path) -> Iterator[tuple[Path, str]]:
    """Skills that were added one by one in the Claude app, and those that come with it."""
    for folder in _newest_first(home, "skills-plugin/*/*/skills"):
        yield folder, "Claude app"


def _app_plugins(home: Path) -> Iterator[tuple[Path, str]]:
    """Plugins that were installed in the Claude app, with their names."""
    for file in _newest_first(home, "*/*/rpm/manifest.json"):
        try:
            plugins = json.loads(file.read_bytes())["plugins"]
            installed = [(file.parent / it["id"], str(it["name"])) for it in plugins]
        except (OSError, ValueError, KeyError, TypeError):
            continue  # The list belongs to the Claude app. A folder can still be given.
        for folder, listed_as in installed:
            yield folder, _own_name(folder) or listed_as


def _own_name(plugin: Path) -> str:
    """The app's list has only a code for some plugins. Their own files have the name."""
    try:
        name = json.loads((plugin / ".claude-plugin/plugin.json").read_bytes())["name"]
    except (OSError, ValueError, KeyError, TypeError):
        return ""
    return name if isinstance(name, str) else ""


def _newest_first(home: Path, pattern: str) -> list[Path]:
    """The account that was used last comes first."""
    found = (home / CLAUDE_APP).glob(pattern)
    return sorted(found, key=lambda path: path.stat().st_mtime, reverse=True)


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


@dataclass(frozen=True, slots=True)
class Measured:
    """What a model got wrong in a round without a skill, on every part of a task."""

    task: str
    model: str
    wrong: tuple[str, ...]


def measured(past: Iterable[PastRun]) -> tuple[Measured, ...]:
    """The newest such round for each task and model. Made-up ones say nothing about a model."""
    found: dict[tuple[str, str], Measured] = {}
    for it in past:
        if it.run is None or it.run.stand_in or it.run.settings.problems:
            continue
        task, model = it.run.settings.task, it.run.settings.model.name
        if (task, model) not in found and (wrong := _wrong(it.folder)):
            found[task, model] = Measured(task, model, wrong)
    return tuple(found.values())


def _wrong(folder: Path) -> tuple[str, ...]:
    """Every part that the model did not get right each time it tried, by the saved results."""
    try:
        results = json.loads((folder / "results.json").read_bytes())
        tries = Counter(it["problem"] for it in results["reviews"] if it["setup"] == "none")
        solved = next(it["times_solved"] for it in results["setups"] if it["id"] == "none")
        return tuple(name for name in solved if solved[name] < tries[name])
    except (OSError, ValueError, KeyError, TypeError, StopIteration):
        return ()  # It was never opened, or it is a review, which has no parts to choose.


@dataclass(frozen=True, slots=True)
class Baseline:
    """How much of a whole task a model got right without a skill."""

    task: str
    model: str
    # Bugs found on average in a review, or parts that it got right every time it tried them.
    found: float
    most: int
    tries: int
    # Measured by the makers of openskillsbench, and not in a run on this computer.
    is_ours: bool = False

    @property
    def is_too_easy(self) -> bool:
        """Less than one is left for a skill to find."""
        return self.most - self.found < 1


def baselines(past: Iterable[PastRun]) -> tuple[Baseline, ...]:
    """The newest such result for each task and model. An older one may be from another task."""
    found: dict[tuple[str, str], Baseline] = {}
    for it in past:
        run = it.run
        if run is None or run.stand_in or run.settings.problems or it.standing is Standing.CHANGED:
            continue
        task, model = run.settings.task, run.settings.model.name
        if (task, model) not in found and (baseline := _baseline(it.folder, task, model)):
            found[task, model] = baseline
    return tuple(found.values())


def _baseline(folder: Path, task: str, model: str) -> Baseline | None:
    """From the saved results. A review counts bugs. Other tasks count the parts they got right."""
    try:
        results = json.loads((folder / "results.json").read_bytes())
        alone = next(it for it in results["setups"] if it["id"] == "none")
        if "bugs_per_review" in alone:
            reviews, most = int(alone["reviews"]), len(alone["runs_that_found"])
            return Baseline(task, model, float(alone["bugs_per_review"]), most, reviews)
        tries = Counter(it["problem"] for it in results["reviews"] if it["setup"] == "none")
        solved = alone["times_solved"]
        right = [name for name in solved if 0 < tries[name] <= solved[name]]
        total = sum(tries.values())
        return Baseline(task, model, len(right), len(solved), total) if total else None
    except (OSError, ValueError, KeyError, TypeError, StopIteration):
        return None  # It was never opened, or it is a design, which only you can judge.
