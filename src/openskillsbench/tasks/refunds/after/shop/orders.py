"""Placing, shipping and cancelling orders."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime

from shop.models import Line, Order, OrderError
from shop.payments import Gateway
from shop.staff import NotAllowed, Role, Staff, check_role
from shop.store import Store

SHIPPING_FEES = {"standard": 5, "express": 15}
MAX_DISCOUNT_PERCENT = 50


def place_order(
    store: Store,
    gateway: Gateway,
    customer: str,
    items: dict[str, int],
    delivery: str,
    discount_percent: int,
    now: datetime,
) -> Order:
    if not items:
        raise OrderError("An order needs at least one item.")
    if delivery not in SHIPPING_FEES:
        raise OrderError(f"There is no {delivery} delivery.")
    if not 0 <= discount_percent <= MAX_DISCOUNT_PERCENT:
        raise OrderError(f"A discount is 0 to {MAX_DISCOUNT_PERCENT} percent.")
    lines = tuple(
        Line(sku, quantity, _discounted(store.price(sku), discount_percent))
        for sku, quantity in items.items()
    )
    for line in lines:
        if line.quantity > store.stock(line.sku):
            raise OrderError(f"Only {store.stock(line.sku)} of {line.sku} left.")

    order = Order(
        id=store.next_order_id(),
        customer=customer,
        lines=lines,
        discount_percent=discount_percent,
        shipping_fee=SHIPPING_FEES[delivery],
        placed_at=now,
    )
    receipt = gateway.charge(customer, order.total_cents)
    order = replace(order, charge_id=receipt.id)
    for line in lines:
        store.take_stock(line.sku, line.quantity)
    store.save_order(order)
    return order


def ship_order(store: Store, order_id: str, now: datetime) -> Order:
    order = _open_order(store, order_id)
    shipped = replace(order, shipped_at=now)
    store.save_order(shipped)
    return shipped


def cancel_order(store: Store, gateway: Gateway, staff: Staff, order_id: str) -> Order:
    if not check_role(staff, Role.SUPPORT):
        raise NotAllowed("Only support can cancel an order.")
    order = _open_order(store, order_id)
    gateway.refund(order.charge_id, order.total_cents, reference=f"cancel-{order.id}")
    for line in order.lines:
        store.return_stock(line.sku, line.quantity)
    cancelled = replace(order, is_cancelled=True)
    store.save_order(cancelled)
    return cancelled


def _open_order(store: Store, order_id: str) -> Order:
    order = store.order(order_id)
    if order.is_cancelled:
        raise OrderError(f"Order {order.id} is cancelled.")
    if order.shipped_at is not None:
        raise OrderError(f"Order {order.id} has already shipped.")
    return order


def _discounted(price_cents: int, percent: int) -> int:
    return price_cents - price_cents * percent // 100
