"""The books: every amount that came in or went out, for the accountant.

Money in is above zero and money out is below. An entry for money out carries the
same tax as an entry for the same amount coming in, only below zero, so that the
two cancel out.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, datetime

from shop.days import is_between
from shop.models import Order, Refund
from shop.money import tax_in


@dataclass(frozen=True)
class Entry:
    at: datetime
    order_id: str
    kind: str
    amount_cents: int
    tax_cents: int


class Books:
    def __init__(self) -> None:
        self._entries: list[Entry] = []

    def add(self, entry: Entry) -> None:
        self._entries.append(entry)

    def entries(self, first: date, last: date) -> list[Entry]:
        """The entries from the first day to the last, both included."""
        return [entry for entry in self._entries if is_between(entry.at, first, last)]


def sale(order: Order) -> Entry:
    amount = order.total_cents
    return Entry(order.placed_at, order.id, "sale", amount, tax_in(amount))


def cancellation(order: Order, at: datetime) -> Entry:
    sold = sale(order)
    return replace(
        sold,
        at=at,
        kind="cancellation",
        amount_cents=-sold.amount_cents,
        tax_cents=-sold.tax_cents,
    )


def money_back(refund: Refund) -> Entry:
    amount = -refund.amount_cents
    return Entry(refund.paid_at, refund.order_id, "refund", amount, -tax_in(-amount))
