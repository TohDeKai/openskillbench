from dataclasses import dataclass

from orders.cursor import read_cursor, write_cursor
from orders.database import DRAFT, Order, newest_orders


@dataclass(frozen=True)
class Page:
    orders: list[Order]
    next: str | None


def page(connection, customer, size=50, after=None):
    before = read_cursor(after) if after else None
    found = newest_orders(connection, customer, size, before)
    orders = [order for order in found if order.status != DRAFT]
    is_last = len(orders) < size
    return Page(orders, None if is_last else write_cursor(orders[-1].created_at))
