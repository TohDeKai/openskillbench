"""Slips for the people who pack the orders."""

from __future__ import annotations

from shop.models import Order
from shop.store import Store


def packing_slip(store: Store, order: Order) -> list[str]:
    """What to take off the shelves for an order, one product on each row."""
    units = store.catalog.to_pack(order.items)
    return [f"{units[sku]} x {store.catalog.product(sku).name}" for sku in sorted(units)]


def to_reorder(store: Store, keep: int) -> dict[str, int]:
    """How many units to buy of each product to have at least `keep` on the shelves."""
    left = {sku: store.stock.left(sku) for sku in store.catalog.stocked()}
    return {sku: keep - units for sku, units in left.items() if units < keep}
