"""The numbers and sentences about the bugs that reviews found."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from openskillsbench.model import Score, Setup, Task
from openskillsbench.results import (
    Comparison,
    Gap,
    Review,
    SetupResult,
    Verdict,
    Words,
    answer,
    average,
    cost_against,
    gap_json,
    of_setup,
    pairs,
    review_json,
    run_json,
    setup_json,
)

CLEAR_GAP = 1.5
# The clear gap was worked out for tasks with this many bugs.
BUGS_TO_COMPARE = 6
WORDS = Words(
    where="On this task",
    more="found more bugs",
    fewer="found fewer bugs",
    measure="bugs found",
    cut_short="reviews, so they may have found fewer bugs than they could",
)


@dataclass(frozen=True, slots=True)
class BugResult(SetupResult[Score]):
    @property
    def bugs(self) -> tuple[int, ...]:
        return tuple(len(review.score.bugs_found) for review in self.reviews)

    @property
    def bugs_per_review(self) -> float | None:
        return average(self.bugs)

    @property
    def false_alarms(self) -> float | None:
        return average(len(review.score.unmatched) for review in self.reviews)

    @property
    def cost_per_bug(self) -> float | None:
        if not sum(self.bugs):
            return None
        return sum(review.cost_usd for review in self.reviews) / sum(self.bugs)

    def found(self, bug: str) -> int:
        return sum(bug in review.score.bugs_found for review in self.reviews)


BugComparison = Comparison[Task, BugResult]


def by_setup(setups: Iterable[Setup], reviews: Iterable[Review[Score]]) -> tuple[BugResult, ...]:
    done = tuple(reviews)
    return tuple(BugResult(setup, of_setup(setup, done)) for setup in setups)


def gaps(results: tuple[BugResult, ...], runs: int) -> tuple[Gap[BugResult], ...]:
    if any(len(result.reviews) < runs for result in results):
        return ()
    return tuple(_gap(first, second, runs) for first, second in pairs(results))


def _gap(first: BugResult, second: BugResult, runs: int) -> Gap[BugResult]:
    extra = sum(first.bugs) - sum(second.bugs)
    verdict: Verdict = "too close to call"
    if abs(extra) >= CLEAR_GAP * runs:
        verdict = "more" if extra > 0 else "fewer"
    return Gap(first, second, extra / runs, verdict)


def bug_answer(results: tuple[BugResult, ...], runs: int) -> tuple[str, ...]:
    none, a, b = results
    costs = f"Per review, {_against(a, none)}; {_against(b, none)}."
    return answer(gaps(results, runs), WORDS, costs)


def _against(skill: BugResult, none: BugResult) -> str:
    cost = cost_against(skill, none)
    mine, theirs = f"{skill.false_alarms or 0:.1f}", f"{none.false_alarms or 0:.1f}"
    if mine == theirs:
        return f"{cost} and raised as many false alarms ({mine})"
    word = "more" if float(mine) > float(theirs) else "fewer"
    return f"{cost} and raised {word} false alarms ({mine} against {theirs})"


def to_json(page: BugComparison) -> dict[str, Any]:
    return {
        **run_json(page),
        "clear_gap": CLEAR_GAP,
        "answer": bug_answer(page.results, page.runs),
        "gaps": [gap_json(gap) for gap in gaps(page.results, page.runs)],
        "setups": [_setup_json(page, result) for result in page.results],
        "reviews": [
            {**review_json(review), "bugs_found": sorted(review.score.bugs_found)}
            for review in page.reviews
        ],
    }


def _setup_json(page: BugComparison, result: BugResult) -> dict[str, Any]:
    return {
        **setup_json(result),
        "bugs_found": result.bugs,
        "bugs_per_review": result.bugs_per_review,
        "runs_that_found": {bug.id: result.found(bug.id) for bug in page.task.bugs},
        "false_alarms_per_review": result.false_alarms,
        "cost_per_bug_usd": result.cost_per_bug,
    }
