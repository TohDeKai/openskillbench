"""The numbers and sentences about the blind choices between designs."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from openskillsbench.designs.choices import Places, Round
from openskillsbench.model import BriefSet, Look, Setup, SetupId
from openskillsbench.problems.summary import CLEAR_CHANCE, can_be_clear, chance_alone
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

WORDS = Words(
    where="In your blind choices",
    more="ranked higher",
    fewer="ranked lower",
    measure="design",
    cut_short="pages, so they may be unfinished",
)


@dataclass(frozen=True, slots=True)
class DesignResult(SetupResult[Look]):
    @property
    def missing(self) -> int:
        return sum(not review.score.shown for review in self.reviews)

    @property
    def sideways(self) -> int:
        return sum(review.score.sideways for review in self.reviews)

    @property
    def faint(self) -> int:
        return sum(review.score.faint > 0 for review in self.reviews)

    @property
    def broken(self) -> int:
        return sum(review.score.errors > 0 for review in self.reviews)

    @property
    def reached_out(self) -> int:
        return sum(review.score.outside > 0 for review in self.reviews)


@dataclass(frozen=True, slots=True)
class DesignComparison(Comparison[BriefSet, DesignResult]):
    # Both stay empty until the user has chosen in every round and asked who made what.
    rounds: tuple[Round, ...] = ()
    places: Mapping[str, Places] | None = None
    has_fonts: bool = True

    def first(self, setup: SetupId) -> int:
        """In how many rounds it had the best page, alone or with another."""
        places = self.places or {}
        return sum(
            places[it.id][setup] == 1 and any(entry.setup == setup for entry in it.shown)
            for it in self.rounds
        )

    def tally(self, first: SetupId, second: SetupId) -> tuple[int, int, int]:
        """How many rounds the first one won, lost and tied against the second."""
        gaps = [places[second] - places[first] for places in (self.places or {}).values()]
        won, lost = sum(gap > 0 for gap in gaps), sum(gap < 0 for gap in gaps)
        return won, lost, len(gaps) - won - lost


def by_setup(setups: Iterable[Setup], reviews: Iterable[Review[Look]]) -> tuple[DesignResult, ...]:
    done = tuple(reviews)
    return tuple(DesignResult(setup, of_setup(setup, done)) for setup in setups)


def gaps(page: DesignComparison) -> tuple[Gap[DesignResult], ...]:
    if page.places is None:
        return ()
    return tuple(_gap(page, first, second) for first, second in pairs(page.results))


def _gap(page: DesignComparison, first: DesignResult, second: DesignResult) -> Gap[DesignResult]:
    won, lost, _ = page.tally(first.setup.id, second.setup.id)
    verdict: Verdict = "too close to call"
    # If both were equally good, each would win a round as often as the other: a sign test.
    if chance_alone([(1, 0)] * won + [(0, 1)] * lost, 1) < CLEAR_CHANCE:
        verdict = "more" if won > lost else "fewer"
    return Gap(first, second, won - lost, verdict)


def design_answer(page: DesignComparison) -> tuple[str, ...]:
    none, a, b = page.results
    costs = f"Per page, {cost_against(a, none)}; {cost_against(b, none)}."
    return answer(gaps(page), WORDS, costs)


def fewest_rounds() -> int:
    """With fewer rounds than this, even winning all of them is no clear answer."""
    return next(rounds for rounds in range(1, 100) if can_be_clear(rounds, 1))


def to_json(page: DesignComparison) -> dict[str, Any]:
    return {
        **run_json(page),
        "clear_chance": CLEAR_CHANCE,
        "chosen": page.places is not None,
        "answer": design_answer(page),
        "gaps": [gap_json(gap) for gap in gaps(page)],
        "rounds": {name: dict(places) for name, places in (page.places or {}).items()},
        "setups": [_setup_json(page, result) for result in page.results],
        "reviews": [review_json(review) for review in page.reviews],
    }


def _setup_json(page: DesignComparison, result: DesignResult) -> dict[str, Any]:
    return {
        **setup_json(result),
        "rounds_first": page.first(result.setup.id) if page.places is not None else None,
        "pages_missing": result.missing,
        "pages_sideways_on_a_phone": result.sideways,
        "pages_with_faint_text": result.faint,
        "pages_with_script_errors": result.broken,
        "pages_asking_for_outside_files": result.reached_out,
    }
