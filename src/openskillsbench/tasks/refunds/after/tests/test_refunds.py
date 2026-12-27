import unittest
from datetime import UTC, datetime, timedelta

from shop.app import App
from shop.payments import SandboxGateway
from shop.staff import Role, Staff
from shop.store import Store

MANAGER = Staff("Lena", Role.MANAGER)
SHIPPED = datetime(2026, 3, 2, 9, tzinfo=UTC)
ORDER = {"customer": "kim@example.com", "items": {"mug": 2, "tray": 1}, "delivery": "standard"}
REFUND = {"order_id": "A1001", "items": {"mug": 1}, "reason": "Chipped"}


class RefundTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = SHIPPED
        self.store = Store(prices={"mug": 1200, "tray": 3000}, stock={"mug": 5, "tray": 5})
        self.gateway = SandboxGateway()
        self.app = App(self.store, self.gateway, lambda: self.now)
        self.app.handle(MANAGER, "POST /orders", ORDER)

    def ship(self) -> None:
        self.app.handle(MANAGER, "POST /orders/ship", {"order_id": "A1001"})

    def test_returning_one_item_pays_back_its_price(self) -> None:
        self.ship()

        response = self.app.handle(MANAGER, "POST /orders/refund", REFUND)

        self.assertEqual(response.body, {"refund_id": "A1001-R1", "amount_cents": 1200})
        self.assertEqual(self.store.stock("mug"), 4)

    def test_an_order_that_has_not_shipped_is_refused(self) -> None:
        response = self.app.handle(MANAGER, "POST /orders/refund", REFUND)

        self.assertEqual(response.status, 409)

    def test_a_refund_after_30_days_is_refused(self) -> None:
        self.ship()
        self.now = SHIPPED + timedelta(days=30, seconds=1)

        response = self.app.handle(MANAGER, "POST /orders/refund", REFUND)

        self.assertEqual(response.status, 409)

    def test_more_than_was_ordered_is_refused(self) -> None:
        self.ship()

        response = self.app.handle(MANAGER, "POST /orders/refund", {**REFUND, "items": {"mug": 3}})

        self.assertEqual(response.body, {"error": "Only 2 of mug can still be refunded."})


if __name__ == "__main__":
    unittest.main()
