"""Coupons that take a fixed amount off an order."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime

from shop.days import shop_day
from shop.models import OrderError
from shop.money import in_dollars


@dataclass(frozen=True)
class Coupon:
    """`last_day` is the last day on which the coupon still works."""

    code: str
    cents_off: int
    for_items_from_cents: int
    last_day: date

    def __post_init__(self) -> None:
        if not 0 < self.cents_off * 2 <= self.for_items_from_cents:
            raise ValueError("A coupon takes off at most half the price of the items.")


class Coupons:
    def __init__(self, coupons: Iterable[Coupon]) -> None:
        self._coupons = {coupon.code.upper(): coupon for coupon in coupons}

    def cents_off(self, code: str, items_cents: int, now: datetime) -> int:
        coupon = self._coupons.get(code.upper())
        if coupon is None:
            raise OrderError(f"There is no coupon {code}.")
        if shop_day(now) > coupon.last_day:
            raise OrderError(f"The coupon {coupon.code} is no longer valid.")
        if items_cents < coupon.for_items_from_cents:
            lowest = in_dollars(coupon.for_items_from_cents)
            raise OrderError(f"The coupon {coupon.code} needs items for {lowest} or more.")
        return coupon.cents_off
