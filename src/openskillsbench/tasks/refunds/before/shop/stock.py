"""The units on the shelves."""

from __future__ import annotations

from collections.abc import Mapping

from shop.models import OrderError


class Stock:
    def __init__(self, units: Mapping[str, int]) -> None:
        self._units = dict(units)

    def left(self, sku: str) -> int:
        return self._units.get(sku, 0)

    def check(self, units: Mapping[str, int]) -> None:
        for sku, wanted in units.items():
            if wanted > self.left(sku):
                raise OrderError(f"Only {self.left(sku)} of {sku} left.")

    def take(self, units: Mapping[str, int]) -> None:
        """Take units off the shelves: all of them, or none if there are too few."""
        self.check(units)
        for sku, quantity in units.items():
            self._units[sku] = self.left(sku) - quantity

    def put_back(self, units: Mapping[str, int]) -> None:
        for sku, quantity in units.items():
            self._units[sku] = self.left(sku) + quantity
