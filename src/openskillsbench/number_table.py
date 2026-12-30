"""The table with the numbers of each setup.

Badges and the coloured ends of the bars say how far a skill is from no skill.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from openskillsbench.page import table, text
from openskillsbench.results import SetupResult, duration, money

BADGE = '<span class="badge '
NOTE = """<p class="quiet after-table">The badges compare each skill with no skill. Green is better,
red is worse. With few tries, a small difference can be luck. The coloured end of a bar is the same
difference: filled where a skill has more, outlined where it has less. Each row has its own scale.
</p>"""


@dataclass(frozen=True, slots=True)
class Row[R]:
    label: str
    show: Callable[[R], object]
    # What the badges and bars compare. Without it, the row has none.
    value: Callable[[R], float | None] | None = None
    lower: str = "fewer"
    higher: str = "more"
    is_more_better: bool = False


@dataclass(frozen=True, slots=True)
class _Difference:
    """How far a skill is from no skill."""

    words: str
    is_better: bool

    @property
    def colour(self) -> str:
        return "better" if self.is_better else "worse"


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
    cells = [
        (row.label, *(_cell(row, result, none, _longest(row, results)) for result in results))
        for row in rows
    ]
    shown = table(f"{each}, for each setup", head, cells, "three")
    return shown + NOTE if BADGE in shown else shown


def _longest[R: SetupResult[Any]](row: Row[R], results: Sequence[R]) -> float:
    """The largest number of a row, which gets a bar of the full length."""
    if row.value is None:
        return 0
    return max((row.value(it) or 0 for it in results if it.reviews), default=0)


def _cell[R: SetupResult[Any]](row: Row[R], result: R, none: R, longest: float) -> str:
    if not result.reviews:
        return "–"
    shown, apart = str(row.show(result)), _difference(row, result, none)
    if apart:
        badge = f'{BADGE}{apart.colour}">{apart.words}</span>'
        shown = f'<span class="number">{shown}</span> {badge}'
    return shown + _bar(row, result, none, apart, longest)


def _bar[R: SetupResult[Any]](
    row: Row[R], result: R, none: R, apart: _Difference | None, longest: float
) -> str:
    """The number as a length. The cell already says it in words, so it is not read aloud."""
    mine = row.value(result) if row.value else None
    if mine is None or not longest:
        return ""
    theirs = (row.value(none) or 0) if row.value and apart else mine
    parts = f'<i style="width:{min(mine, theirs) / longest:.1%}"></i>'
    if apart:
        kind = f"{apart.colour} {'over' if mine > theirs else 'under'}"
        parts += f'<i class="{kind}" style="width:{abs(mine - theirs) / longest:.1%}"></i>'
    return f'<span class="length" aria-hidden="true">{parts}</span>'


def _difference[R: SetupResult[Any]](row: Row[R], result: R, none: R) -> _Difference | None:
    # In a run that is not finished, one setup may have had the easier part so far.
    if row.value is None or result is none or _tries(result) != _tries(none):
        return None
    mine, theirs = row.value(result), row.value(none)
    if mine is None or theirs is None:
        return None
    is_more = mine > theirs
    if theirs:
        percent = round(abs(mine / theirs - 1) * 100)
        words = f"{percent:,}% {row.higher if is_more else row.lower}" if percent else ""
    else:
        words = "up from 0" if is_more else ""
    return _Difference(words, is_more is row.is_more_better) if words else None


def _tries(result: SetupResult[Any]) -> set[tuple[str, int]]:
    return {(review.planned.problem, review.planned.run) for review in result.reviews}
