"""Products, stock, orders and refunds, held in memory."""

from __future__ import annotations

from itertools import count
from typing import TYPE_CHECKING

from shop.models import Order, OrderError

if TYPE_CHECKING:
    from shop.refunds import Refund


class Store:
    def __init__(self, prices: dict[str, int], stock: dict[str, int]) -> None:
        self._prices = dict(prices)
        self._stock = dict(stock)
        self._orders: dict[str, Order] = {}
        self._order_numbers = count(1001)
        self._refunds: list[Refund] = []

    def next_order_id(self) -> str:
        return f"A{next(self._order_numbers)}"

    def next_refund_id(self, order_id: str) -> str:
        return f"{order_id}-R{len(self.refunds_for(order_id)) + 1}"

    def price(self, sku: str) -> int:
        if sku not in self._prices:
            raise OrderError(f"There is no product {sku}.")
        return self._prices[sku]

    def stock(self, sku: str) -> int:
        return self._stock.get(sku, 0)

    def take_stock(self, sku: str, quantity: int) -> None:
        if quantity > self.stock(sku):
            raise OrderError(f"Only {self.stock(sku)} of {sku} left.")
        self._stock[sku] = self.stock(sku) - quantity

    def return_stock(self, sku: str, quantity: int) -> None:
        self._stock[sku] = self.stock(sku) + quantity

    def save_order(self, order: Order) -> None:
        self._orders[order.id] = order

    def order(self, order_id: str) -> Order:
        if order_id not in self._orders:
            raise OrderError(f"There is no order {order_id}.")
        return self._orders[order_id]

    def orders(self) -> tuple[Order, ...]:
        return tuple(self._orders.values())

    def add_refund(self, refund: Refund) -> None:
        self._refunds.append(refund)

    def refunds_for(self, order_id: str) -> tuple[Refund, ...]:
        return tuple(refund for refund in self._refunds if refund.order_id == order_id)

    def refunded_quantities(self, order_id: str) -> dict[str, int]:
        """How many units of each product on an order have been refunded so far."""
        return {
            line.sku: line.quantity
            for refund in self.refunds_for(order_id)
            for line in refund.lines
        }
