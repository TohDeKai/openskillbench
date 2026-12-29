"""A running count of what was sold, so that reports need not read every order."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping


class Tally:
    def __init__(self) -> None:
        self._sold: Counter[str] = Counter()

    def add(self, items: Mapping[str, int]) -> None:
        self._sold.update(items)

    def remove(self, items: Mapping[str, int]) -> None:
        self._sold = self._sold - Counter(items)

    def sold(self) -> Counter[str]:
        """Units sold so far for each product code, without the cancelled orders."""
        return self._sold
