from dataclasses import dataclass
from zoneinfo import ZoneInfo

from revenue.database import cents_by_month, orders_between
from revenue.periods import month_in, shown_in


@dataclass(frozen=True)
class Order:
    id: int
    cents: int
    shown_at: str


@dataclass(frozen=True)
class Month:
    cents: int
    orders: tuple[Order, ...]


class Dashboard:
    def __init__(self, connection, shop_zone):
        self._connection = connection
        self._shop_zone = ZoneInfo(shop_zone)

    def month(self, year, month, viewer_zone):
        zone = ZoneInfo(viewer_zone)
        start, end = month_in(zone, year, month)
        orders = tuple(
            Order(number, cents, shown_in(zone, placed_at))
            for number, placed_at, cents in orders_between(self._connection, start, end)
        )
        return Month(sum(order.cents for order in orders), orders)

    def year(self, year, viewer_zone):
        found = cents_by_month(self._connection, year)
        return {month: found.get(month, 0) for month in range(1, 13)}
