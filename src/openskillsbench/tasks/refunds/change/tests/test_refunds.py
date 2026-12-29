import unittest
from datetime import timedelta

from shop.app import Response
from shop.staff import Staff
from tests.shop_example import MANAGER, PACKER, SUPPORT, ExampleShop


class RefundTests(unittest.TestCase):
    def setUp(self) -> None:
        self.shop = ExampleShop()
        self.stock = self.shop.store.stock
        self.order_id = self.shop.place(mug=2, tray=2)

    def refund(
        self, items: dict[str, int], reason: str = "changed mind", staff: Staff = MANAGER
    ) -> Response:
        body = {"order_id": self.order_id, "items": items, "reason": reason}
        return self.shop.app.handle(staff, "POST /orders/refund", body)

    def test_returning_one_item_pays_back_its_price(self) -> None:
        self.shop.ship(self.order_id)

        response = self.refund({"mug": 1})

        self.assertEqual(response.body, {"refund_id": "R501", "amount_cents": 1200})
        self.assertEqual(self.stock.left("mug"), 8)
        self.assertEqual(
            self.shop.store.outbox.emails()[-1].text, "We paid you back $12.00 for order A1001."
        )

    def test_the_last_item_brings_the_shipping_fee(self) -> None:
        self.shop.ship(self.order_id)

        amounts = [
            self.refund(items).body["amount_cents"]
            for items in ({"mug": 2}, {"tray": 1}, {"tray": 1})
        ]

        self.assertEqual(amounts, [2400, 3000, 3500])

    def test_damaged_items_stay_out_of_the_stock(self) -> None:
        self.shop.ship(self.order_id)

        self.assertEqual(self.refund({"mug": 1}, reason="damaged").status, 200)

        self.assertEqual(self.stock.left("mug"), 7)

    def test_an_order_that_has_not_shipped_is_refused(self) -> None:
        self.assertEqual(self.refund({"mug": 1}).status, 409)

    def test_a_refund_is_possible_until_the_thirtieth_day(self) -> None:
        self.shop.ship(self.order_id)

        self.shop.now += timedelta(days=30)
        self.assertEqual(self.refund({"mug": 1}).status, 200)
        self.shop.now += timedelta(days=1)
        self.assertEqual(self.refund({"mug": 1}).status, 409)

    def test_more_than_is_left_is_refused(self) -> None:
        self.shop.ship(self.order_id)
        self.refund({"mug": 1})

        response = self.refund({"mug": 2})

        self.assertEqual(response.body, {"error": "Only 1 of mug can still be returned."})

    def test_support_needs_a_manager_above_the_limit(self) -> None:
        self.shop.ship(self.order_id)

        self.assertEqual(self.refund({"mug": 1}, staff=PACKER).status, 403)
        self.assertEqual(self.refund({"tray": 2}, staff=SUPPORT).status, 403)
        self.assertEqual(self.refund({"mug": 1}, staff=SUPPORT).status, 200)

    def test_a_refused_refund_changes_nothing(self) -> None:
        self.shop.ship(self.order_id)
        self.shop.gateway.is_refusing = True

        self.assertEqual(self.refund({"mug": 1}).status, 409)

        self.assertEqual(self.stock.left("mug"), 7)
        self.assertEqual(self.shop.store.refunds(), ())

    def test_the_refunds_of_an_order_can_be_listed(self) -> None:
        self.shop.ship(self.order_id)
        self.refund({"mug": 1}, reason="wrong item")

        body = {"order_id": self.order_id}
        response = self.shop.app.handle(PACKER, "GET /orders/refunds", body)

        listed = {
            "refund_id": "R501",
            "items": {"mug": 1},
            "amount_cents": 1200,
            "reason": "wrong item",
        }
        self.assertEqual(response.body, {"refunds": [listed], "total_cents": 1200})

    def test_an_unknown_reason_is_refused(self) -> None:
        self.shop.ship(self.order_id)

        self.assertEqual(self.refund({"mug": 1}, reason="rain").status, 400)


if __name__ == "__main__":
    unittest.main()
