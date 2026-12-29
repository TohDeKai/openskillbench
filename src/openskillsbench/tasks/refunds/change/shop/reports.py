"""Figures for the owners."""

from __future__ import annotations

from datetime import date, timedelta

from shop.days import is_between, month_days
from shop.store import Store


def monthly_revenue(store: Store, year: int, month: int) -> int:
    """Cents that came in during a month, less what went back out."""
    return sum(entry.amount_cents for entry in store.books.entries(*month_days(year, month)))


def weekly_refunds(store: Store, monday: date) -> tuple[int, int]:
    """How many refunds were paid in the week from a Monday, and the cents they add up to."""
    next_monday = monday + timedelta(days=6)
    amounts = [
        refund.amount_cents
        for refund in store.refunds()
        if is_between(refund.paid_at, monday, next_monday)
    ]
    return len(amounts), sum(amounts)


def best_sellers(store: Store, count: int) -> list[tuple[str, int]]:
    """The products that sold most, each with the units that customers kept."""
    kept = store.tally.sold().copy()
    for refund in store.refunds():
        for line in refund.lines:
            kept[line.sku] -= line.quantity
    sold = [(sku, units) for sku, units in kept.items() if units > 0]
    ranked = sorted(sold, key=lambda item: (-item[1], item[0]))
    return ranked[:count]
