from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

Thinking = Literal["low", "medium", "high", "xhigh", "max"]
KeyHeader = Literal["x-api-key", "bearer"]
SetupId = Literal["none", "a", "b"]
LimitName = Literal["total", "per_review"]
LOCAL_HOSTS = ("localhost", "127.0.0.1", "host.docker.internal")
# As the answer file, it means that every change in the project is the answer.
WHOLE_PROJECT = "."


def is_on_this_computer(address: str) -> bool:
    return urlsplit(address).hostname in LOCAL_HOSTS


@dataclass(frozen=True, slots=True)
class Prices:
    input: float
    cache_write: float
    cache_read: float
    output: float


FREE = Prices(0, 0, 0, 0)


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
    # Empty for a model that needs no key.
    key_variable: str
    key_header: KeyHeader
    prices: Prices
    # How much the model thinks. Without it, Claude Code decides.
    thinking: Thinking | None = None
    # How many tokens fit in one conversation. Without it, Claude Code goes by the model's name.
    context: int | None = None

    @property
    def is_local(self) -> bool:
        """Whether a program on this computer runs it, or passes the calls on."""
        return is_on_this_computer(self.address)

    @property
    def is_free(self) -> bool:
        return self.prices == FREE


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
    needs_browser: bool = False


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
    # It stopped without an answer, so it was told once that nobody can answer and to finish.
    told_to_go_on: bool = False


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
    needs_browser: bool = False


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


@dataclass(frozen=True, slots=True)
class Case:
    """A project with a bug in it, and a report of what people saw."""

    id: str
    title: str
    # The kind of bug, such as "Timing".
    group: str
    # For the results page only. The agent never gets to see it.
    cause: str
    folder: Path


@dataclass(frozen=True, slots=True)
class CaseSet:
    id: str
    title: str
    problems: tuple[Case, ...]
    is_chosen: bool
    fingerprint: str


class Result(StrEnum):
    SOLVED = "solved"
    WRONG = "wrong answer"
    SLOW = "too slow"
    CRASHED = "crashed"
    MISSING = "no program"
    FIXED = "fixed"
    NOT_FIXED = "not fixed"
    UNCHANGED = "nothing changed"


@dataclass(frozen=True, slots=True)
class Judgement:
    result: Result
    passed: int
    tests: int
    slowest: float
    detail: str

    @property
    def is_solved(self) -> bool:
        return self.result in (Result.SOLVED, Result.FIXED)


@dataclass(frozen=True, slots=True)
class Brief:
    id: str
    kind: str
    title: str
    text: str


@dataclass(frozen=True, slots=True)
class BriefSet:
    id: str
    title: str
    briefs: tuple[Brief, ...]
    fingerprint: str


@dataclass(frozen=True, slots=True)
class Look:
    """What the automatic checks found on a page. They say nothing about its design."""

    shown: bool
    sideways: bool = False
    faint: int = 0
    errors: int = 0
    outside: int = 0


# Tasks of several parts, where hidden tests decide if each one is solved.
TestedTask = ProblemSet | CaseSet
AnyTask = Task | TestedTask | BriefSet


class Stopped(Exception):
    """The user stopped it. What is finished is saved."""


class UserError(Exception):
    """A problem the user can fix. The message is shown as is, so it must never hold a key.

    What to type next is kept apart, because the app has a button for it.
    """

    def __init__(self, problem: str, to_type_next: str = "") -> None:
        super().__init__(f"{problem} {to_type_next}".rstrip())
        self.problem = problem


class LimitError(UserError):
    """A spending limit that the user can raise."""

    def __init__(self, limit: LimitName, problem: str, to_type_next: str) -> None:
        super().__init__(problem, to_type_next)
        self.limit = limit
