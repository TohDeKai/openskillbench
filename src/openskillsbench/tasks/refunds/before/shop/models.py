"""The records the shop keeps."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


class OrderError(Exception):
    """A request the shop refuses. Staff see the message."""


@dataclass(frozen=True)
class Line:
    """One product on an order.

    `unit_cents` is what the customer paid for one unit, after any discount.
    """

    sku: str
    quantity: int
    unit_cents: int

    def __post_init__(self) -> None:
        if self.quantity < 1:
            raise OrderError("A quantity must be at least 1.")


@dataclass(frozen=True)
class Order:
    """An order, with one line per product.

    `shipping_fee` is in whole dollars, the way the carrier bills it.
    """

    id: str
    customer: str
    lines: tuple[Line, ...]
    discount_percent: int
    shipping_fee: int
    placed_at: datetime
    charge_id: str = ""
    shipped_at: datetime | None = None
    is_cancelled: bool = False

    @property
    def total_cents(self) -> int:
        items = sum(line.unit_cents * line.quantity for line in self.lines)
        return items + self.shipping_fee * 100

    def line(self, sku: str) -> Line:
        for line in self.lines:
            if line.sku == sku:
                return line
        raise OrderError(f"Order {self.id} has no {sku}.")
