"""Figures for the monthly books."""

from __future__ import annotations

from shop.models import Order
from shop.store import Store


def monthly_revenue(store: Store, year: int, month: int) -> int:
    """Cents taken in one month, less the refunds paid out in it."""
    taken = sum(order.total_cents for order in _orders_placed_in(store, year, month))
    return taken - monthly_refunds(store, year, month)


def monthly_refunds(store: Store, year: int, month: int) -> int:
    """Cents paid back to customers in one month."""
    return sum(
        refund.amount_cents
        for order in _orders_placed_in(store, year, month)
        for refund in store.refunds_for(order.id)
    )


def _orders_placed_in(store: Store, year: int, month: int) -> list[Order]:
    return [
        order
        for order in store.orders()
        if not order.is_cancelled and (order.placed_at.year, order.placed_at.month) == (year, month)
    ]
