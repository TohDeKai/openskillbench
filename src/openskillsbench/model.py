"""Types shared by every module. This file imports no other module of the package."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Literal

KeyHeader = Literal["x-api-key", "bearer"]
SetupId = Literal["none", "a", "b"]


@dataclass(frozen=True, slots=True)
class Prices:
    """US dollars per million tokens."""

    input: float
    cache_write: float
    cache_read: float
    output: float


@dataclass(frozen=True, slots=True)
class Usage:
    input: int = 0
    cache_write: int = 0
    cache_read: int = 0
    output: int = 0

    def __add__(self, other: Usage) -> Usage:
        return Usage(
            self.input + other.input,
            self.cache_write + other.cache_write,
            self.cache_read + other.cache_read,
            self.output + other.output,
        )

    @property
    def total(self) -> int:
        return self.input + self.cache_write + self.cache_read + self.output


@dataclass(frozen=True, slots=True)
class Model:
    address: str
    name: str
    key_variable: str
    key_header: KeyHeader
    prices: Prices


@dataclass(frozen=True, slots=True)
class Limits:
    total_usd: float
    review_usd: float
    review_minutes: float


@dataclass(frozen=True, slots=True)
class Settings:
    skills: tuple[Path, Path]
    model: Model
    limits: Limits
    runs: int
    task: str


@dataclass(frozen=True, slots=True)
class Skill:
    name: str
    folder: Path
    fingerprint: str


@dataclass(frozen=True, slots=True)
class Setup:
    """One side of the comparison: nothing installed, or one skill."""

    id: SetupId
    label: str
    skill: Skill | None


@dataclass(frozen=True, slots=True)
class PlannedReview:
    number: int
    setup: SetupId
    run: int

    @property
    def id(self) -> str:
        return f"{self.number:02d}-{self.setup}-{self.run}"


@dataclass(frozen=True, slots=True)
class Call:
    """One model call, as the key proxy counted it."""

    asked_for: str
    status: int
    usage: Usage
    cost_usd: float


class Outcome(StrEnum):
    FINISHED = "finished"
    TIME_LIMIT = "time limit"
    SPENDING_LIMIT = "spending limit"
    ERROR = "error"


@dataclass(frozen=True, slots=True)
class Attempt:
    """What came back from one container. `findings` is untrusted text, or None if no file."""

    outcome: Outcome
    seconds: float
    transcript: bytes
    findings: str | None
    detail: str = ""


@dataclass(frozen=True, slots=True)
class ReviewRequest:
    run_id: str
    review_id: str
    workspace: Path
    prompt: str
    skill: Skill | None
    model: Model
    key: str
    budget_usd: float
    minutes: float


OnCall = Callable[[Call], None]
RunReview = Callable[[ReviewRequest, OnCall], Attempt]


@dataclass(frozen=True, slots=True)
class Place:
    file: str
    first: int
    last: int


@dataclass(frozen=True, slots=True)
class Planted:
    """A planted bug, or a harmless look-alike. Any of its places counts as a match."""

    id: str
    title: str
    why: str
    places: tuple[Place, ...]


@dataclass(frozen=True, slots=True)
class Task:
    id: str
    title: str
    folder: Path
    prompt: str
    bugs: tuple[Planted, ...]
    look_alikes: tuple[Planted, ...]
    fingerprint: str


@dataclass(frozen=True, slots=True)
class Finding:
    file: str
    line: int
    problem: str


@dataclass(frozen=True, slots=True)
class Match:
    finding: Finding
    bug: str


@dataclass(frozen=True, slots=True)
class Unmatched:
    """A finding on no planted bug. It counts as a false alarm until a person says otherwise."""

    finding: Finding
    look_alike: str | None


@dataclass(frozen=True, slots=True)
class Score:
    matches: tuple[Match, ...]
    unmatched: tuple[Unmatched, ...]
    readable: bool

    @property
    def bugs_found(self) -> frozenset[str]:
        return frozenset(match.bug for match in self.matches)


class UserError(Exception):
    """A problem the user can fix. The message is shown as is, so it must never hold a key."""
