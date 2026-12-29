"""The blind rounds: three pages for one brief, shown in random order, and how they were ranked."""

from __future__ import annotations

import json
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from openskillsbench import to_type
from openskillsbench.designs.looks import look_at
from openskillsbench.model import Brief, BriefSet, Look, SetupId, UserError
from openskillsbench.runs import Run, SavedReview, saved_reviews, write_file

SCHEMA = 1
# For each setup, 1 is the best place. Two setups can share a place.
Places = Mapping[SetupId, int]


@dataclass(frozen=True, slots=True)
class Entry:
    setup: SetupId
    look: Look
    folder: Path

    @property
    def name(self) -> str:
        return self.folder.parent.name


@dataclass(frozen=True, slots=True)
class Round:
    id: str
    brief: Brief
    run: int
    # In the order they are shown, which says nothing about who made them.
    entries: tuple[Entry, ...]

    @property
    def shown(self) -> tuple[Entry, ...]:
        return tuple(entry for entry in self.entries if entry.look.shown)

    @property
    def needs_a_choice(self) -> bool:
        return len(self.shown) > 1


@dataclass(frozen=True, slots=True)
class Choices:
    rounds: Mapping[str, Places]
    is_revealed: bool = False


def make_rounds(run: Run, task: BriefSet) -> tuple[Round, ...]:
    done = ((it.planned, it) for it in saved_reviews(run))
    saved = {(planned.problem, planned.run, planned.setup): it for planned, it in done}
    if left := len(run.plan) - len(saved):
        raise UserError(
            f"{left} of {len(run.plan)} pages are not made yet. Go on with `compare` first, so "
            "that you can choose between all of them."
        )
    rounds = [
        _round(run, brief, number, [saved[brief.id, number, setup.id] for setup in run.setups])
        for brief in task.briefs
        for number in range(1, run.settings.runs + 1)
    ]
    random.Random(f"{run.id}/rounds").shuffle(rounds)  # noqa: S311
    return tuple(rounds)


def _round(run: Run, brief: Brief, number: int, saved: list[SavedReview]) -> Round:
    name = f"{brief.id}-{number}"
    entries = [Entry(it.planned.setup, look_at(it.folder, run.id), it.folder) for it in saved]
    random.Random(f"{run.id}/{name}").shuffle(entries)  # noqa: S311
    return Round(name, brief, number, tuple(entries))


def rank(entries: Sequence[Entry], given: Mapping[SetupId, int]) -> dict[SetupId, int]:
    """Number the places from 1 without holes. A page that could not be shown comes last."""
    last = max(given.values(), default=0) + 1
    raw = {entry.setup: given[entry.setup] if entry.look.shown else last for entry in entries}
    order = sorted(set(raw.values()))
    return {setup: order.index(place) + 1 for setup, place in raw.items()}


def decided(rounds: Sequence[Round], choices: Choices) -> dict[str, Places]:
    """What was chosen, with the rounds that had at most one page to show."""
    alone = {
        it.id: rank(it.entries, {entry.setup: 1 for entry in it.shown})
        for it in rounds
        if not it.needs_a_choice
    }
    return {**alone, **choices.rounds}


def load_choices(run: Run) -> Choices:
    file = run.folder / "choices.json"
    if not file.exists():
        return Choices({})
    known = {setup.id for setup in run.setups}
    try:
        data = json.loads(file.read_bytes())
        rounds = {str(name): dict(places) for name, places in data["rounds"].items()}
        good = data["schema"] == SCHEMA and all(
            places.keys() == known and all(type(place) is int for place in places.values())
            for places in rounds.values()
        )
        if not good:
            raise ValueError
        return Choices(cast("dict[str, Places]", rounds), data["revealed"] is True)
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise UserError(f"{file} is damaged. Move it away to choose again.") from error


def save_choices(run: Run, choices: Choices) -> None:
    data = {
        "schema": SCHEMA,
        "revealed": choices.is_revealed,
        "rounds": {name: dict(places) for name, places in choices.rounds.items()},
    }
    write_file(run.folder / "choices.json", (json.dumps(data, indent=2) + "\n").encode(), None)


def judge_command(run: Run) -> str:
    return to_type("judge", str(run.folder))
