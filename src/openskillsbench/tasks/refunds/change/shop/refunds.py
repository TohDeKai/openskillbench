"""Paying customers back for items they return."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime

from shop.books import money_back
from shop.days import shop_day
from shop.models import Line, Order, OrderError, Reason, Refund
from shop.money import in_dollars
from shop.payments import Gateway
from shop.staff import Role, Staff, check_role
from shop.store import Store

RETURN_DAYS = 30
SUPPORT_LIMIT_CENTS = 5000


def refund_order(
    store: Store,
    gateway: Gateway,
    staff: Staff,
    order_id: str,
    items: Mapping[str, int],
    reason: Reason,
    now: datetime,
) -> Refund:
    order = store.order(order_id)
    _check_return_window(order, now)
    lines = _returned_lines(store, order, items)
    amount_cents = _amount_due(store, order, lines)
    earlier = sum(refund.amount_cents for refund in store.refunds_for(order.id))
    if earlier + amount_cents > SUPPORT_LIMIT_CENTS:
        check_role(staff, Role.MANAGER)

    # An order can have several refunds, and two of them must not look the same to
    # the payment provider.
    reference = f"refund-{order.id}-{len(store.refunds_for(order.id)) + 1}"
    receipt = gateway.refund(order.charge_id, amount_cents, reference)

    refund = Refund(
        id=store.next_refund_id(),
        order_id=order.id,
        lines=lines,
        amount_cents=amount_cents,
        reason=reason,
        receipt_id=receipt.id,
        paid_at=now,
    )
    _record(store, order, refund)
    return refund


def _check_return_window(order: Order, now: datetime) -> None:
    if order.shipped_at is None:
        raise OrderError(f"Order {order.id} has not shipped.")
    if (shop_day(now) - shop_day(order.shipped_at)).days > RETURN_DAYS:
        raise OrderError(f"Order {order.id} shipped more than {RETURN_DAYS} days ago.")


def _returned_lines(store: Store, order: Order, items: Mapping[str, int]) -> tuple[Line, ...]:
    if not items:
        raise OrderError("A refund needs at least one item.")
    came_back = store.units_back(order.id)
    lines = []
    for sku, quantity in items.items():
        line, before = order.line(sku), came_back[sku]
        if quantity > line.quantity - before:
            raise OrderError(f"Only {line.quantity - before} of {sku} can still be returned.")
        paid_cents = _paid_for(line, before + quantity) - _paid_for(line, before)
        lines.append(Line(sku, quantity, paid_cents))
    return tuple(lines)


def _paid_for(line: Line, units: int) -> int:
    return line.paid_cents * units // line.quantity


def _amount_due(store: Store, order: Order, lines: tuple[Line, ...]) -> int:
    """What to pay back for these lines, with the shipping fee if they are the last ones."""
    due = sum(line.paid_cents for line in lines)
    came_back = store.units_back(order.id)
    came_back.update({line.sku: line.quantity for line in lines})
    is_everything_back = all(came_back[line.sku] == line.quantity for line in order.lines)
    return due + order.shipping_cents if is_everything_back else due


def _record(store: Store, order: Order, refund: Refund) -> None:
    store.save_refund(refund)
    store.books.add(money_back(refund))
    if refund.reason is not Reason.DAMAGED:
        store.stock.put_back(store.catalog.to_pack({line.sku: line.quantity for line in refund.lines}))
    text = f"We paid you back {in_dollars(refund.amount_cents)} for order {order.id}."
    store.outbox.add(f"refunded-{refund.id}", order.customer, text)
