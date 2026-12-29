"""Figures for the owners."""

from __future__ import annotations

from shop.days import month_days
from shop.store import Store


def monthly_revenue(store: Store, year: int, month: int) -> int:
    """Cents that came in during a month, less what went back out."""
    return sum(entry.amount_cents for entry in store.books.entries(*month_days(year, month)))


def best_sellers(store: Store, count: int) -> list[tuple[str, int]]:
    """The products that sold most, each with its units."""
    sold = store.tally.sold()
    ranked = sorted(sold.items(), key=lambda item: (-item[1], item[0]))
    return ranked[:count]
