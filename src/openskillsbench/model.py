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
    problems: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Skill:
    name: str
    folder: Path
    fingerprint: str


@dataclass(frozen=True, slots=True)
class Setup:
    id: SetupId
    label: str
    skill: Skill | None


@dataclass(frozen=True, slots=True)
class PlannedReview:
    number: int
    setup: SetupId
    run: int
    problem: str = ""

    @property
    def id(self) -> str:
        if self.problem:
            return f"{self.number:03d}-{self.problem}-{self.setup}-{self.run}"
        return f"{self.number:02d}-{self.setup}-{self.run}"


@dataclass(frozen=True, slots=True)
class Assignment:
    """What the agent is asked to do, where, and the file it leaves its answer in."""

    prompt: str
    workspace: Path
    answer_file: str


@dataclass(frozen=True, slots=True)
class Call:
    asked_for: str
    status: int
    usage: Usage
    cost_usd: float
    has_skill: bool = False


class Outcome(StrEnum):
    FINISHED = "finished"
    TIME_LIMIT = "time limit"
    SPENDING_LIMIT = "spending limit"
    LENGTH_LIMIT = "length limit"
    ERROR = "error"


@dataclass(frozen=True, slots=True)
class Attempt:
    outcome: Outcome
    seconds: float
    transcript: bytes
    answer: str | None
    detail: str = ""


@dataclass(frozen=True, slots=True)
class ReviewRequest:
    run_id: str
    review_id: str
    workspace: Path
    prompt: str
    answer_file: str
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


@dataclass(frozen=True, slots=True)
class Check:
    """One test of a program: what it is given, and the right answer."""

    given: str
    wanted: str


@dataclass(frozen=True, slots=True)
class Problem:
    id: str
    title: str
    statement: str
    starter: str
    # The method to fill in. Empty for a program that reads its input and prints its answer.
    function: str
    samples: tuple[Check, ...]
    hidden: tuple[Check, ...]


@dataclass(frozen=True, slots=True)
class ProblemSet:
    id: str
    title: str
    problems: tuple[Problem, ...]
    is_chosen: bool
    fingerprint: str


class Result(StrEnum):
    SOLVED = "solved"
    WRONG = "wrong answer"
    SLOW = "too slow"
    CRASHED = "crashed"
    MISSING = "no program"


@dataclass(frozen=True, slots=True)
class Judgement:
    result: Result
    passed: int
    tests: int
    slowest: float
    detail: str


AnyTask = Task | ProblemSet


class UserError(Exception):
    """A problem the user can fix. The message is shown as is, so it must never hold a key."""
