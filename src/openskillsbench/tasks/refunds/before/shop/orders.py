"""Placing, shipping and cancelling orders."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime

from shop.books import cancellation, sale
from shop.models import Line, Order, OrderError
from shop.money import in_dollars, share
from shop.payments import Gateway
from shop.staff import Role, Staff, check_role
from shop.store import Store

SHIPPING_CENTS = {"standard": 500, "express": 1500}


def place_order(
    store: Store,
    gateway: Gateway,
    customer: str,
    items: Mapping[str, int],
    delivery: str,
    coupon: str | None,
    now: datetime,
) -> Order:
    if delivery not in SHIPPING_CENTS:
        raise OrderError(f"There is no {delivery} delivery.")
    order = Order(
        id=store.next_order_id(),
        customer=customer,
        lines=_price(store, items, coupon, now),
        shipping_cents=SHIPPING_CENTS[delivery],
        placed_at=now,
    )
    units = store.catalog.to_pack(items)
    store.stock.check(units)
    receipt = gateway.charge(customer, order.total_cents)

    order = replace(order, charge_id=receipt.id)
    store.save_order(order)
    store.stock.take(units)
    store.tally.add(items)
    store.books.add(sale(order))
    text = f"Thank you for order {order.id}. You paid {in_dollars(order.total_cents)}."
    store.outbox.add(f"placed-{order.id}", customer, text)
    return order


def ship_order(store: Store, order_id: str, now: datetime) -> Order:
    order = replace(_open_order(store, order_id), shipped_at=now)
    store.save_order(order)
    store.outbox.add(f"shipped-{order.id}", order.customer, f"Order {order.id} is on its way.")
    return order


def cancel_order(
    store: Store, gateway: Gateway, staff: Staff, order_id: str, now: datetime
) -> Order:
    check_role(staff, Role.SUPPORT)
    order = _open_order(store, order_id)
    gateway.refund(order.charge_id, order.total_cents, reference=f"cancel-{order.id}")

    cancelled = replace(order, is_cancelled=True)
    store.save_order(cancelled)
    store.stock.put_back(store.catalog.to_pack(order.items))
    store.tally.remove(order.items)
    store.books.add(cancellation(order, now))
    store.outbox.add(f"cancelled-{order.id}", order.customer, f"Order {order.id} is cancelled.")
    return cancelled


def _open_order(store: Store, order_id: str) -> Order:
    order = store.order(order_id)
    if order.is_cancelled:
        raise OrderError(f"Order {order.id} is cancelled.")
    if order.shipped_at is not None:
        raise OrderError(f"Order {order.id} has already shipped.")
    return order


def _price(
    store: Store, items: Mapping[str, int], coupon: str | None, now: datetime
) -> tuple[Line, ...]:
    if not items:
        raise OrderError("An order needs at least one item.")
    if min(items.values()) < 1:
        raise OrderError("A quantity must be at least 1.")
    full = [store.catalog.product(sku).price_cents * items[sku] for sku in items]
    off = store.coupons.cents_off(coupon, sum(full), now) if coupon else 0
    paid = [cents - less for cents, less in zip(full, share(off, full), strict=True)]
    return tuple(Line(sku, items[sku], cents) for sku, cents in zip(items, paid, strict=True))
