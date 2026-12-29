import unittest
from datetime import UTC, datetime

from shop.reports import best_sellers, monthly_revenue
from tests.shop_example import SUPPORT, ExampleShop


class ReportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.shop = ExampleShop()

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


if __name__ == "__main__":
    unittest.main()
