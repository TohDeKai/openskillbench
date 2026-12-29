"""Everything the shop keeps, held in memory."""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from shop.books import Books
from shop.catalog import Catalog, Product
from shop.coupons import Coupon, Coupons
from shop.models import Order, OrderError
from shop.outbox import Outbox
from shop.stock import Stock
from shop.tally import Tally

FIRST_ORDER_NUMBER = 1001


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

    def next_order_id(self) -> str:
        return f"A{FIRST_ORDER_NUMBER + len(self._orders)}"

    def save_order(self, order: Order) -> None:
        self._orders[order.id] = order

    def order(self, order_id: str) -> Order:
        if order_id not in self._orders:
            raise OrderError(f"There is no order {order_id}.")
        return self._orders[order_id]
