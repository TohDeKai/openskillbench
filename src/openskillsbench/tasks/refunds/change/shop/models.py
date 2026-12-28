"""The records the shop keeps."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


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


class Reason(StrEnum):
    DAMAGED = "damaged"
    WRONG_ITEM = "wrong item"
    CHANGED_MIND = "changed mind"


@dataclass(frozen=True)
class Refund:
    """Items that came back, and what the customer got for them.

    `amount_cents` is what was paid back in all. It is more than the lines add up
    to when the shipping fee is in it.
    """

    id: str
    order_id: str
    lines: tuple[Line, ...]
    amount_cents: int
    reason: Reason
    receipt_id: str
    paid_at: datetime
