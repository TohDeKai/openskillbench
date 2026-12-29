import io
import unittest

from orders import BadCursor, connect, page, write_csv

NOON = 1772452800


class OrdersTest(unittest.TestCase):
    def setUp(self):
        self.connection = connect(":memory:")
        self.addCleanup(self.connection.close)

    def add(self, count, customer="ana", status="paid"):
        start = self.connection.execute("SELECT count(*) FROM orders").fetchone()[0]
        rows = [
            (number, customer, NOON + number * 60, status, 1000 + number)
            for number in range(start + 1, start + count + 1)
        ]
        self.connection.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?)", rows)

    def test_the_newest_orders_are_on_the_first_page(self):
        self.add(7)

        first = page(self.connection, "ana", size=3)
        second = page(self.connection, "ana", size=3, after=first.next)
        third = page(self.connection, "ana", size=3, after=second.next)

        self.assertEqual([order.id for order in first.orders], [7, 6, 5])
        self.assertEqual([order.id for order in second.orders], [4, 3, 2])
        self.assertEqual([order.id for order in third.orders], [1])
        self.assertIsNone(third.next)

    def test_everybody_sees_their_own_orders(self):
        self.add(2)
        self.add(1, customer="rui")

        self.assertEqual([order.id for order in page(self.connection, "ana").orders], [2, 1])

    def test_drafts_are_not_in_the_list(self):
        self.add(2)
        self.add(1, status="draft")

        self.assertEqual([order.id for order in page(self.connection, "ana").orders], [2, 1])

    def test_the_download_has_more_than_one_page(self):
        self.add(250)
        file = io.StringIO()
        write_csv(self.connection, "ana", file)

        lines = file.getvalue().splitlines()
        self.assertEqual(lines[0], "id,created_at,status,cents")
        self.assertEqual(len(lines), 251)

    def test_a_cursor_that_is_not_ours(self):
        for text in ("7", "abc", "é", "bnVsbA=="):
            with self.assertRaises(BadCursor):
                page(self.connection, "ana", after=text)


if __name__ == "__main__":
    unittest.main()
