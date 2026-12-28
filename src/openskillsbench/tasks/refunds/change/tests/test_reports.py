import unittest
from datetime import UTC, date, datetime, timedelta

from shop.models import Reason
from shop.refunds import refund_order
from shop.reports import best_sellers, monthly_revenue, weekly_refunds
from tests.shop_example import MANAGER, SUPPORT, ExampleShop


class ReportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.shop = ExampleShop()

    def refund(self, order_id: str, **items: int) -> None:
        reason, now = Reason.CHANGED_MIND, self.shop.now
        refund_order(self.shop.store, self.shop.gateway, MANAGER, order_id, items, reason, now)

    def test_revenue_counts_a_month_in_the_time_of_the_shop(self) -> None:
        self.shop.now = datetime(2026, 3, 31, 15, 59, tzinfo=UTC)
        self.shop.place(mug=1)
        self.shop.now = datetime(2026, 3, 31, 16, 0, tzinfo=UTC)
        self.shop.place(tray=1)

        self.assertEqual(monthly_revenue(self.shop.store, 2026, 3), 1700)
        self.assertEqual(monthly_revenue(self.shop.store, 2026, 4), 3500)

    def test_a_cancelled_order_leaves_nothing_in_the_books(self) -> None:
        order_id = self.shop.place(pot=1)
        self.shop.app.handle(SUPPORT, "POST /orders/cancel", {"order_id": order_id})

        self.assertEqual(monthly_revenue(self.shop.store, 2026, 3), 0)

    def test_best_sellers_leave_out_cancelled_orders(self) -> None:
        self.shop.place(mug=2, tray=3)
        order_id = self.shop.place(mug=4)
        self.shop.app.handle(SUPPORT, "POST /orders/cancel", {"order_id": order_id})

        self.assertEqual(best_sellers(self.shop.store, 5), [("tray", 3), ("mug", 2)])

    def test_best_sellers_leave_out_what_came_back(self) -> None:
        order_id = self.shop.place(mug=4, tray=3)
        self.shop.ship(order_id)
        self.refund(order_id, mug=2)

        self.assertEqual(best_sellers(self.shop.store, 5), [("tray", 3), ("mug", 2)])

    def test_a_refund_counts_in_the_month_it_is_paid(self) -> None:
        order_id = self.shop.place(mug=2)
        self.shop.ship(order_id)
        self.shop.now += timedelta(days=30)
        self.refund(order_id, mug=1)

        self.assertEqual(monthly_revenue(self.shop.store, 2026, 3), 2900)
        self.assertEqual(monthly_revenue(self.shop.store, 2026, 4), -1200)

    def test_weekly_refunds_count_and_add_up_a_week(self) -> None:
        order_id = self.shop.place(mug=3, tray=1)
        self.shop.ship(order_id)
        self.refund(order_id, mug=1)
        self.shop.now += timedelta(days=6)
        self.refund(order_id, tray=1)

        self.assertEqual(weekly_refunds(self.shop.store, date(2026, 3, 2)), (2, 4200))
        self.assertEqual(weekly_refunds(self.shop.store, date(2026, 2, 16)), (0, 0))


if __name__ == "__main__":
    unittest.main()
