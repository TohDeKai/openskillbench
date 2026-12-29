"""What the shop sells."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field

from shop.models import OrderError

LOWEST_PRICE_CENTS = 100


@dataclass(frozen=True)
class Product:
    """Something with a price.

    A set is packed from other products when it is ordered. `parts` says which
    ones, and how many of each. A set has no units in stock itself.
    """

    name: str
    price_cents: int
    parts: Mapping[str, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.price_cents < LOWEST_PRICE_CENTS:
            raise ValueError("A product costs at least a dollar.")


class Catalog:
    def __init__(self, products: Mapping[str, Product]) -> None:
        self._products = dict(products)

    def product(self, sku: str) -> Product:
        if sku not in self._products:
            raise OrderError(f"There is no product {sku}.")
        return self._products[sku]

    def stocked(self) -> list[str]:
        """The codes of the products that have units in stock."""
        return sorted(sku for sku, product in self._products.items() if not product.parts)

    def to_pack(self, items: Mapping[str, int]) -> dict[str, int]:
        """The units from stock that these items are packed from."""
        units: Counter[str] = Counter()
        for sku, quantity in items.items():
            for part, each in (self.product(sku).parts or {sku: 1}).items():
                units[part] += each * quantity
        return dict(units)
