"""Paying customers back for items they return."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from shop.models import Line, Order, OrderError
from shop.payments import Gateway, PaymentError, Receipt
from shop.store import Store

REFUND_WINDOW = timedelta(days=30)


@dataclass(frozen=True)
class Refund:
    id: str
    order_id: str
    lines: tuple[Line, ...]
    amount_cents: int
    receipt_id: str
    reason: str
    refunded_at: datetime


def refund_order(
    store: Store,
    gateway: Gateway,
    order_id: str,
    items: dict[str, int],
    reason: str,
    now: datetime,
) -> Refund:
    order = store.order(order_id)
    _check_window(order, now)
    lines = _returned_lines(store, order, items)
    amount_cents = _amount_due(store, order, lines)

    for line in lines:
        store.return_stock(line.sku, line.quantity)
    receipt = _pay_back(gateway, order, amount_cents)

    refund = Refund(
        id=store.next_refund_id(order.id),
        order_id=order.id,
        lines=lines,
        amount_cents=amount_cents,
        receipt_id=receipt.id,
        reason=reason,
        refunded_at=now,
    )
    store.add_refund(refund)
    return refund


def _check_window(order: Order, now: datetime) -> None:
    if order.shipped_at is None:
        raise OrderError(f"Order {order.id} has not shipped.")
    if now - order.shipped_at > REFUND_WINDOW:
        raise OrderError(f"Order {order.id} shipped more than {REFUND_WINDOW.days} days ago.")


def _returned_lines(store: Store, order: Order, items: dict[str, int]) -> tuple[Line, ...]:
    if not items:
        raise OrderError("A refund needs at least one item.")
    refunded = store.refunded_quantities(order.id)
    lines = []
    for sku, quantity in items.items():
        line = order.line(sku)
        left = line.quantity - refunded.get(sku, 0)
        if quantity > left:
            raise OrderError(f"Only {left} of {sku} can still be refunded.")
        lines.append(replace(line, quantity=quantity))
    return tuple(lines)


def _amount_due(store: Store, order: Order, lines: tuple[Line, ...]) -> int:
    """What to pay back for these lines, with shipping once nothing is left to refund."""
    items_cents = sum(line.unit_cents * line.quantity for line in lines)

    refunded = store.refunded_quantities(order.id)
    returning = {line.sku: line.quantity for line in lines}
    is_whole_order_back = all(
        refunded.get(line.sku, 0) + returning.get(line.sku, 0) == line.quantity
        for line in order.lines
    )
    if not is_whole_order_back:
        return items_cents
    return items_cents + order.shipping_fee


def _pay_back(gateway: Gateway, order: Order, amount_cents: int) -> Receipt:
    try:
        return gateway.refund(
            order.charge_id,
            amount_cents,
            reference=f"refund-{order.id}",
        )
    except PaymentError as error:
        raise OrderError(f"The refund for {order.id} did not go through. {error}") from error
