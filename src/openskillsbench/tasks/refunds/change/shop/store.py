"""Everything the shop keeps, held in memory."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping

from shop.books import Books
from shop.catalog import Catalog, Product
from shop.coupons import Coupon, Coupons
from shop.models import Order, OrderError, Refund
from shop.outbox import Outbox
from shop.stock import Stock
from shop.tally import Tally

FIRST_ORDER_NUMBER = 1001
FIRST_REFUND_NUMBER = 501


class Store:
    def __init__(
        self,
        products: Mapping[str, Product],
        stock: Mapping[str, int],
        coupons: Iterable[Coupon] = (),
    ) -> None:
        self.catalog = Catalog(products)
        self.stock = Stock(stock)
        self.coupons = Coupons(coupons)
        self.tally = Tally()
        self.books = Books()
        self.outbox = Outbox()
        self._orders: dict[str, Order] = {}
        self._refunds: list[Refund] = []

    def next_order_id(self) -> str:
        return f"A{FIRST_ORDER_NUMBER + len(self._orders)}"

    def save_order(self, order: Order) -> None:
        self._orders[order.id] = order

    def order(self, order_id: str) -> Order:
        if order_id not in self._orders:
            raise OrderError(f"There is no order {order_id}.")
        return self._orders[order_id]

    def next_refund_id(self) -> str:
        return f"R{FIRST_REFUND_NUMBER + len(self._refunds)}"

    def save_refund(self, refund: Refund) -> None:
        self._refunds.append(refund)

    def refunds(self) -> tuple[Refund, ...]:
        return tuple(self._refunds)

    def refunds_for(self, order_id: str) -> tuple[Refund, ...]:
        return tuple(refund for refund in self._refunds if refund.order_id == order_id)

    def units_back(self, order_id: str) -> Counter[str]:
        """How many units of each product on an order have come back so far."""
        units: Counter[str] = Counter()
        for refund in self.refunds_for(order_id):
            for line in refund.lines:
                units[line.sku] += line.quantity
        return units
