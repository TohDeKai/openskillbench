"""Products, stock and orders, held in memory."""

from __future__ import annotations

from itertools import count

from shop.models import Order, OrderError


class Store:
    def __init__(self, prices: dict[str, int], stock: dict[str, int]) -> None:
        self._prices = dict(prices)
        self._stock = dict(stock)
        self._orders: dict[str, Order] = {}
        self._order_numbers = count(1001)

    def next_order_id(self) -> str:
        return f"A{next(self._order_numbers)}"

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
