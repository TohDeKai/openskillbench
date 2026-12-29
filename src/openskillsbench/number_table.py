"""The table with the numbers of each setup, and badges for how far a skill is from no skill."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from openskillsbench.page import table, text
from openskillsbench.results import SetupResult, duration, money

BADGE = '<span class="badge '
NOTE = """<p class="quiet after-table">The badges compare each skill with no skill. Green is better,
red is worse. With few tries, a small difference can be luck.</p>"""


@dataclass(frozen=True, slots=True)
class Row[R]:
    label: str
    show: Callable[[R], object]
    # What the badges compare. Without it, the row has none.
    value: Callable[[R], float | None] | None = None
    lower: str = "fewer"
    higher: str = "more"
    is_more_better: bool = False


def cost[R](label: str, value: Callable[[R], float | None], missing: str = "–") -> Row[R]:
    def show(result: R) -> str:
        dollars = value(result)
        return missing if dollars is None else money(dollars)

    return Row(label, show, value, "cheaper", "pricier")


def time(label: str) -> Row[SetupResult[Any]]:
    return Row(label, lambda r: duration(r.seconds or 0), lambda r: r.seconds, "shorter", "longer")


def tokens(label: str) -> Row[SetupResult[Any]]:
    return Row(label, lambda r: f"{r.tokens:,.0f}", lambda r: r.tokens)


def share[R: SetupResult[Any]](label: str, counted: Callable[[R], int | None]) -> Row[R]:
    """How many of the tries had something that is better to have less of."""

    def show(result: R) -> str:
        number = counted(result)
        return "–" if number is None else f"{number} of {len(result.reviews)}"

    def value(result: R) -> float | None:
        number = counted(result)
        return None if number is None else number / len(result.reviews)

    return Row(label, show, value)


def loaded(label: str) -> Row[SetupResult[Any]]:
    """No skill has nothing to load, so there is nothing to compare."""
    return Row(label, lambda r: f"{r.loaded} of {len(r.reviews)}" if r.setup.skill else "–")


def numbers[R: SetupResult[Any]](results: Sequence[R], each: str, rows: Iterable[Row[R]]) -> str:
    """A table with a column for each setup."""
    none = next(result for result in results if not result.setup.skill)
    head = (each, *(text(result.setup.label) for result in results))
    cells = [(row.label, *(_cell(row, result, none) for result in results)) for row in rows]
    shown = table(f"{each}, for each setup", head, cells, "three")
    return shown + NOTE if BADGE in shown else shown


def _cell[R: SetupResult[Any]](row: Row[R], result: R, none: R) -> str:
    if not result.reviews:
        return "–"
    shown, badge = str(row.show(result)), _badge(row, result, none)
    return f'<span class="number">{shown}</span> {badge}' if badge else shown


def _badge[R: SetupResult[Any]](row: Row[R], result: R, none: R) -> str:
    # In a run that is not finished, one setup may have had the easier part so far.
    if row.value is None or result is none or _tries(result) != _tries(none):
        return ""
    mine, theirs = row.value(result), row.value(none)
    if mine is None or theirs is None:
        return ""
    is_more = mine > theirs
    if theirs:
        percent = round(abs(mine / theirs - 1) * 100)
        words = f"{percent:,}% {row.higher if is_more else row.lower}" if percent else ""
    else:
        words = "up from 0" if is_more else ""
    colour = "better" if is_more is row.is_more_better else "worse"
    return f'{BADGE}{colour}">{words}</span>' if words else ""


def _tries(result: SetupResult[Any]) -> set[tuple[str, int]]:
    return {(review.planned.problem, review.planned.run) for review in result.reviews}
