"""The records the shop keeps."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


class OrderError(Exception):
    """A request the shop refuses. Staff see the message."""


@dataclass(frozen=True)
class Line:
    """One product on an order.

    `paid_cents` is what the customer paid for all the units together, after any
    coupon.
    """

    sku: str
    quantity: int
    paid_cents: int

    def __post_init__(self) -> None:
        if self.quantity < 1:
            raise OrderError("A quantity must be at least 1.")


@dataclass(frozen=True)
class Order:
    """An order, with one line for each product."""

    id: str
    customer: str
    lines: tuple[Line, ...]
    shipping_cents: int
    placed_at: datetime
    charge_id: str = ""
    shipped_at: datetime | None = None
    is_cancelled: bool = False

    @property
    def total_cents(self) -> int:
        return sum(line.paid_cents for line in self.lines) + self.shipping_cents

    @property
    def items(self) -> dict[str, int]:
        return {line.sku: line.quantity for line in self.lines}

    def line(self, sku: str) -> Line:
        for line in self.lines:
            if line.sku == sku:
                return line
        raise OrderError(f"Order {self.id} has no {sku}.")
