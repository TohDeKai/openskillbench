"""The badges beside the numbers, which say how far a skill is from no skill."""

import re
from dataclasses import replace

import pytest
from test_report import text_of
from test_summary import SETUPS, review

from openskillsbench import number_table
from openskillsbench.model import Score
from openskillsbench.number_table import Row, numbers
from openskillsbench.results import Review
from openskillsbench.summary import BugResult, by_setup

BADGE = re.compile(r'<span class="badge (better|worse)">([^<]+)</span>')
BAR = re.compile(r'<span class="length" aria-hidden="true">(.*?)</span>')
PART = re.compile(r'<i(?: class="([^"]+)")? style="width:([\d.]+)%"></i>')
COST: Row[BugResult] = number_table.cost("Cost", lambda r: r.cost_usd)
FOUND: Row[BugResult] = Row(
    "Bugs", lambda r: r.bugs_per_review, lambda r: r.bugs_per_review, is_more_better=True
)
ALARMS: Row[BugResult] = Row("Alarms", lambda r: r.false_alarms, lambda r: r.false_alarms)


def badges(row: Row[BugResult], *reviews: Review[Score]) -> list[tuple[str, str]]:
    none, *skills = by_setup(SETUPS, reviews)
    return BADGE.findall(numbers((*skills, none), "All reviews", (row,)))


def bars(row: Row[BugResult], *reviews: Review[Score]) -> list[list[tuple[str, str]]]:
    """The parts of each bar, with their widths, for the two skills and then no skill."""
    none, *skills = by_setup(SETUPS, reviews)
    return [PART.findall(it) for it in BAR.findall(numbers((*skills, none), "All reviews", (row,)))]


def test_the_coloured_end_of_a_bar_is_the_distance_from_no_skill() -> None:
    found = bars(
        COST, review("none", 1, cost=0.10), review("a", 1, cost=0.05), review("b", 1, cost=0.20)
    )

    assert found == [
        [("", "25.0"), ("better under", "25.0")],
        [("", "50.0"), ("worse over", "50.0")],
        [("", "50.0")],
    ]


def test_without_a_fair_comparison_the_bars_are_plain() -> None:
    second = review("a", 1, cost=0.05)
    second = replace(second, planned=replace(second.planned, run=2))

    assert bars(COST, review("none", 1, cost=0.10), second) == [[("", "50.0")], [("", "100.0")]]


def test_a_row_of_zeros_or_without_a_number_has_no_bars() -> None:
    loaded: Row[BugResult] = Row("Loaded", lambda r: r.loaded)
    reviews = (review("none", 1, 0), review("a", 1, 0), review("b", 1, 0))

    assert bars(ALARMS, *reviews) == []
    assert bars(loaded, *reviews) == []


def test_a_skill_is_measured_against_no_skill_in_percent() -> None:
    found = badges(
        COST, review("none", 1, cost=0.10), review("a", 1, cost=0.095), review("b", 1, cost=0.25)
    )

    assert found == [("better", "5% cheaper"), ("worse", "150% pricier")]


def test_more_is_better_only_where_the_row_says_so() -> None:
    reviews = (review("none", 4, 4), review("a", 5, 5), review("b", 3, 3))

    assert badges(FOUND, *reviews) == [("better", "25% more"), ("worse", "25% fewer")]
    assert badges(ALARMS, *reviews) == [("worse", "25% more"), ("better", "25% fewer")]


@pytest.mark.parametrize("cost", [0.1, 0.1004])
def test_the_same_number_gets_no_badge_and_no_note(cost: float) -> None:
    results = by_setup(SETUPS, [review("none", 1, cost=0.1), review("a", 1, cost=cost)])

    shown = numbers(results, "All reviews", (COST,))

    assert "badge" not in shown.lower()


def test_from_zero_there_is_no_percentage() -> None:
    found = badges(ALARMS, review("none", 1, 0), review("a", 1, 2), review("b", 1, 0))

    assert found == [("worse", "up from 0")]


def test_a_missing_number_gets_no_badge() -> None:
    per_bug: Row[BugResult] = number_table.cost("Cost", lambda r: r.cost_per_bug, "no bug found")

    assert badges(per_bug, review("none", 0), review("a", 1), review("b", 0)) == []
    assert badges(per_bug, review("none", 1), review("a", 0), review("b", 1)) == []


def test_setups_are_compared_only_on_the_same_tries() -> None:
    """In a run that is not finished, one setup may have had the easier part so far."""
    second = review("a", 1, cost=0.02)
    second = replace(second, planned=replace(second.planned, run=2))

    assert badges(COST, review("none", 1), second) == []
    assert badges(COST, review("none", 1), review("a", 1, cost=0.02), second) == []
    assert badges(COST, review("a", 1, cost=0.02)) == []


def test_counts_are_compared_as_shares_and_no_skill_has_no_badge() -> None:
    found: Row[BugResult] = number_table.share("Found", lambda r: sum(map(bool, r.bugs)))
    again = [review("none", 0), review("a", 1), review("b", 0)]
    second = [replace(it, planned=replace(it.planned, run=2)) for it in again]
    first = [review("none", 1), review("a", 1), review("b", 0)]

    shown = numbers(by_setup(SETUPS, [*first, *second]), "All reviews", (found,))

    text = text_of(f"</style>{shown}")
    assert "Found 1 of 2 2 of 2 100% more 0 of 2 100% fewer" in text


def test_the_note_under_the_table_says_what_the_colours_mean() -> None:
    results = by_setup(SETUPS, [review("none", 1, cost=0.1), review("a", 1, cost=0.2)])

    shown = numbers(results, "All reviews", (COST,))

    said = text_of(f"</style>{shown}")
    assert "The badges compare each skill with no skill. Green is better, red is worse." in said
