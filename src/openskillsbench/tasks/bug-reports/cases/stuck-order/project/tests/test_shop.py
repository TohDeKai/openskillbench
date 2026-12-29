import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from shop import FAILED, PAID, PROCESSING, Shop


class Provider:
    def __init__(self):
        self.payments = []

    def create_payment(self, order, cents):
        self.payments.append((order, cents))
        return f"pay_{len(self.payments)}"


class ShopTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.receipts = []
        self.shop = Shop(
            str(Path(folder.name, "shop.db")),
            Provider(),
            lambda order, cents: self.receipts.append((order, cents)),
        )
        self.order = self.shop.place_order(4990)

    def send(self, number, kind, payment="pay_1"):
        event = {"id": f"evt_{number}", "type": kind, "payment": payment, "created": 1774951200}
        return self.shop.handle_event(event)

    def test_a_payment_that_succeeds(self):
        self.shop.pay(self.order)
        self.assertEqual(self.shop.status(self.order), PROCESSING)
        self.assertEqual(self.send(1, "payment.processing"), 200)
        self.assertEqual(self.send(2, "payment.succeeded"), 200)

        self.assertEqual(self.shop.status(self.order), PAID)
        self.assertEqual(self.receipts, [(self.order, 4990)])

    def test_an_event_that_comes_twice_sends_one_receipt(self):
        self.shop.pay(self.order)
        self.send(1, "payment.succeeded")
        self.send(1, "payment.succeeded")

        self.assertEqual(len(self.receipts), 1)

    def test_paying_again_after_a_payment_failed(self):
        self.shop.pay(self.order)
        self.send(1, "payment.failed")
        self.assertEqual(self.shop.status(self.order), FAILED)

        self.shop.pay(self.order)
        self.send(2, "payment.succeeded", "pay_2")

        self.assertEqual(self.shop.status(self.order), PAID)

    def test_an_order_is_paid_once(self):
        self.shop.pay(self.order)

        with self.assertRaises(ValueError):
            self.shop.pay(self.order)


if __name__ == "__main__":
    unittest.main()
