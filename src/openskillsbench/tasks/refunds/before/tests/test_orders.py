import unittest
from datetime import UTC, datetime

from shop.app import App
from shop.payments import SandboxGateway
from shop.reports import monthly_revenue
from shop.staff import Role, Staff
from shop.store import Store

PACKER = Staff("Ines", Role.PACKER)
SUPPORT = Staff("Omar", Role.SUPPORT)
ORDER = {"customer": "kim@example.com", "items": {"mug": 2}, "delivery": "standard"}


class OrderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.store = Store(prices={"mug": 1200}, stock={"mug": 5})
        self.gateway = SandboxGateway()
        self.app = App(self.store, self.gateway, lambda: datetime(2026, 3, 2, tzinfo=UTC))

    def test_an_order_charges_the_customer_and_takes_stock(self) -> None:
        response = self.app.handle(PACKER, "POST /orders", ORDER)

        self.assertEqual(response.body, {"order_id": "A1001", "total_cents": 2900})
        self.assertEqual(self.gateway.charges["ch_1"].amount_cents, 2900)
        self.assertEqual(self.store.stock("mug"), 3)

    def test_a_discount_lowers_the_price_of_the_items(self) -> None:
        response = self.app.handle(PACKER, "POST /orders", {**ORDER, "discount_percent": 25})

        self.assertEqual(response.body["total_cents"], 2300)

    def test_a_refused_charge_leaves_no_order(self) -> None:
        self.gateway.is_refusing = True

        response = self.app.handle(PACKER, "POST /orders", ORDER)

        self.assertEqual(response.status, 409)
        self.assertEqual(self.store.orders(), ())
        self.assertEqual(self.store.stock("mug"), 5)

    def test_cancelling_pays_back_and_returns_stock(self) -> None:
        self.app.handle(PACKER, "POST /orders", ORDER)

        self.assertEqual(
            self.app.handle(PACKER, "POST /orders/cancel", {"order_id": "A1001"}).status, 403
        )
        self.assertEqual(
            self.app.handle(SUPPORT, "POST /orders/cancel", {"order_id": "A1001"}).status, 200
        )
        self.assertEqual(self.gateway.refunds["cancel-A1001"].amount_cents, 2900)
        self.assertEqual(self.store.stock("mug"), 5)
        self.assertEqual(monthly_revenue(self.store, 2026, 3), 0)


if __name__ == "__main__":
    unittest.main()
