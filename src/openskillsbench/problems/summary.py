"""The numbers and sentences about the problems that were solved."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from math import comb
from typing import Any

from openskillsbench.model import Judgement, ProblemSet, Result, Setup
from openskillsbench.results import (
    Comparison,
    Gap,
    Review,
    SetupResult,
    Verdict,
    Words,
    answer,
    cost_against,
    gap_json,
    of_setup,
    pairs,
    review_json,
    run_json,
    setup_json,
)

# Three pairs are compared, so this keeps the chance of any wrong verdict under 5%.
CLEAR_CHANCE = 0.05 / 3
WORDS = Words(
    where="On these problems",
    more="solved more problems",
    fewer="solved fewer problems",
    measure="problems solved",
    cut_short="tries, so it may have solved fewer problems than it could",
)


@dataclass(frozen=True, slots=True)
class ProblemResult(SetupResult[Judgement]):
    @property
    def solved(self) -> int:
        return sum(review.score.result is Result.SOLVED for review in self.reviews)

    @property
    def cost_per_solved(self) -> float | None:
        if not self.solved:
            return None
        return sum(review.cost_usd for review in self.reviews) / self.solved

    def tries(self, problem: str) -> int:
        return sum(review.planned.problem == problem for review in self.reviews)

    def times_solved(self, problem: str) -> int:
        return sum(
            review.planned.problem == problem and review.score.result is Result.SOLVED
            for review in self.reviews
        )


ProblemComparison = Comparison[ProblemSet, ProblemResult]


def by_setup(
    setups: Iterable[Setup], reviews: Iterable[Review[Judgement]]
) -> tuple[ProblemResult, ...]:
    done = tuple(reviews)
    return tuple(ProblemResult(setup, of_setup(setup, done)) for setup in setups)


def gaps(
    results: tuple[ProblemResult, ...], problems: int, runs: int
) -> tuple[Gap[ProblemResult], ...]:
    if any(len(result.reviews) < problems * runs for result in results):
        return ()
    return tuple(_gap(first, second, runs) for first, second in pairs(results))


def _gap(first: ProblemResult, second: ProblemResult, runs: int) -> Gap[ProblemResult]:
    names = {review.planned.problem for review in first.reviews}
    solved = [(first.times_solved(name), second.times_solved(name)) for name in sorted(names)]
    extra = first.solved - second.solved
    verdict: Verdict = "too close to call"
    if chance_alone(solved, runs) < CLEAR_CHANCE:
        verdict = "more" if extra > 0 else "fewer"
    return Gap(first, second, extra / runs, verdict)


def chance_alone(solved: Sequence[tuple[int, int]], runs: int) -> float:
    """The chance of a gap at least this big if both setups were equally good at every problem.

    Each pair says how often two setups solved one problem. If the setups are equal, any split
    of those successes over their runs is as likely as any other, so all splits can be counted.
    """
    ways = Counter({0: 1})
    for first, second in solved:
        total, grown = first + second, Counter[int]()
        for mine in range(max(0, total - runs), min(runs, total) + 1):
            splits = comb(runs, mine) * comb(runs, total - mine)
            for gap, count in ways.items():
                grown[gap + 2 * mine - total] += count * splits
        ways = grown
    seen = abs(sum(first - second for first, second in solved))
    return sum(count for gap, count in ways.items() if abs(gap) >= seen) / ways.total()


def can_be_clear(problems: int, runs: int) -> bool:
    return chance_alone([(runs, 0)] * problems, runs) < CLEAR_CHANCE


def problem_answer(results: tuple[ProblemResult, ...], problems: int, runs: int) -> tuple[str, ...]:
    none, a, b = results
    costs = f"Per problem, {cost_against(a, none)}; {cost_against(b, none)}."
    return answer(gaps(results, problems, runs), WORDS, costs)


def to_json(page: ProblemComparison) -> dict[str, Any]:
    size = len(page.task.problems)
    return {
        **run_json(page),
        "clear_chance": CLEAR_CHANCE,
        "answer": problem_answer(page.results, size, page.runs),
        "gaps": [gap_json(gap) for gap in gaps(page.results, size, page.runs)],
        "setups": [_setup_json(page, result) for result in page.results],
        "reviews": [review_json(review) for review in page.reviews],
    }


def _setup_json(page: ProblemComparison, result: ProblemResult) -> dict[str, Any]:
    return {
        **setup_json(result),
        "solved": result.solved,
        "times_solved": {it.id: result.times_solved(it.id) for it in page.task.problems},
        "cost_per_solved_usd": result.cost_per_solved,
    }
