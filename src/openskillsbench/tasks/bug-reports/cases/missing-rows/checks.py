import base64
import io
import unittest

from orders import BadCursor, connect, page, write_csv

NOON = 1772452800
INSERT = "INSERT INTO orders VALUES (?, ?, ?, ?, ?)"


class ShortFile(io.StringIO):
    """A file that soon notices when a download never ends."""

    def write(self, text):
        if self.tell() > 500_000:
            raise AssertionError("The download never ends.")
        return super().write(text)


class OrdersCheck(unittest.TestCase):
    def setUp(self):
        self.connection = connect(":memory:")
        self.addCleanup(self.connection.close)

    def add(self, *orders):
        """Each order is its number, the second it was created, and perhaps its status."""
        rows = [
            (number, "ana", NOON + second, status[0] if status else "paid", 100)
            for number, second, *status in orders
        ]
        self.connection.executemany(INSERT, rows)
        self.connection.executemany(INSERT, [(-row[0], "rui", *row[2:]) for row in rows])

    def right(self):
        rows = self.connection.execute(
            "SELECT id FROM orders WHERE customer = 'ana' AND status != 'draft' "
            "ORDER BY created_at DESC, id DESC"
        )
        return [number for (number,) in rows]

    def walk(self, size, between=lambda pages: None):
        pages, after = [], None
        for _ in range(500):
            found = page(self.connection, "ana", size=size, after=after)
            pages.append([order.id for order in found.orders])
            if found.next is None:
                return pages
            after = found.next
            between(pages)
        self.fail("The pages never end.")

    def check_pages(self, size):
        right = self.right()
        pages = self.walk(size)
        self.assertEqual([number for one in pages for number in one], right)
        full = [right[at : at + size] for at in range(0, len(right), size)] or [[]]
        self.assertEqual([len(one) for one in pages], [len(one) for one in full])

    def test_orders_from_the_same_second(self):
        """Many orders from the same second are all in the list, once and in order."""
        self.add(*((number, number // 40) for number in range(1, 200)))
        for size in (1, 7, 40, 50):
            self.check_pages(size)

    def test_drafts_between_the_orders(self):
        """Drafts between the orders do not end the list early or make pages shorter."""
        kinds = {0: "draft", 1: "draft", 2: "paid", 3: "sent"}
        self.add(*((number, number, kinds[number // 5 % 4]) for number in range(1, 120)))
        for size in (1, 4, 10, 25):
            self.check_pages(size)

    def test_only_drafts(self):
        """Somebody who has only drafts sees an empty page, and nothing follows."""
        self.add(*((number, number, "draft") for number in range(1, 30)))
        self.assertEqual(self.walk(10), [[]])

    def test_the_last_page_is_full(self):
        """When the last page is full, no empty page follows."""
        self.add(*((number, number) for number in range(1, 21)))
        self.assertEqual([len(one) for one in self.walk(10)], [10, 10])

    def test_new_orders_in_between(self):
        """New orders that arrive in between do not shift the next page."""
        self.add(*((number, number // 10) for number in range(1, 101)))
        before = self.right()

        def one_more(pages):
            number = 1000 + len(pages)
            self.add((number, number), (number + 500, number))

        found = [number for one in self.walk(9, one_more) for number in one]
        self.assertEqual([number for number in found if number < 1000], before)
        self.assertEqual(len(found), len(set(found)))

    def test_orders_that_are_deleted_in_between(self):
        """If the last order of a page is deleted, the next page is still complete."""
        self.add(*((number, number // 10) for number in range(1, 101)))
        before = self.right()

        def delete_the_last(pages):
            self.connection.execute("DELETE FROM orders WHERE id = ?", (pages[-1][-1],))

        found = [number for one in self.walk(9, delete_the_last) for number in one]
        self.assertEqual(found, before)

    def test_the_download(self):
        """The download has every order, whoever sent hundreds of them at once."""
        kinds = {number: "paid" if number % 9 else "draft" for number in range(1, 2100)}
        self.add(*((number, number // 700, kind) for number, kind in kinds.items()))
        file = ShortFile()
        write_csv(self.connection, "ana", file)

        numbers = [int(line.split(",")[0]) for line in file.getvalue().splitlines()[1:]]
        self.assertEqual(numbers, self.right())

    def test_a_cursor_that_is_not_ours(self):
        """A text that did not come from us raises BadCursor."""
        self.add((1, 1), (2, 2))
        texts = ("x", "é", "null", "[]", '["a", "b"]', "[null, 1]", "{}", '"2 OR 1 = 1"')
        for text in (*texts, *(base64.urlsafe_b64encode(it.encode()).decode() for it in texts)):
            with self.subTest(text), self.assertRaises(BadCursor):
                page(self.connection, "ana", after=text)
