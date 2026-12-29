import unittest

from revenue import Dashboard, Order, connect


class DashboardTest(unittest.TestCase):
    def setUp(self):
        connection = connect(":memory:")
        self.addCleanup(connection.close)
        orders = [
            (1, "2026-02-14T12:00:00+00:00", 1000),
            (2, "2026-03-10T09:30:00+00:00", 2000),
            (3, "2026-03-20T18:00:00+00:00", 4000),
            (4, "2026-12-24T10:00:00+00:00", 8000),
        ]
        connection.executemany("INSERT INTO orders VALUES (?, ?, ?)", orders)
        self.dashboard = Dashboard(connection, "Europe/Lisbon")

    def test_a_month_has_its_orders(self):
        month = self.dashboard.month(2026, 3, "Europe/Lisbon")

        self.assertEqual(month.cents, 6000)
        self.assertEqual([order.id for order in month.orders], [2, 3])

    def test_the_time_is_shown_where_the_viewer_is(self):
        month = self.dashboard.month(2026, 3, "Asia/Singapore")

        self.assertEqual(month.orders[0], Order(2, 2000, "2026-03-10 17:30"))

    def test_the_last_month_of_the_year(self):
        self.assertEqual(self.dashboard.month(2026, 12, "Europe/Lisbon").cents, 8000)

    def test_a_year_has_all_its_months(self):
        year = self.dashboard.year(2026, "Europe/Lisbon")

        self.assertEqual(len(year), 12)
        self.assertEqual((year[2], year[3], year[4], year[12]), (1000, 6000, 0, 8000))


if __name__ == "__main__":
    unittest.main()
