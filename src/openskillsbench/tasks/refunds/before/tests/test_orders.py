import unittest
from datetime import UTC, datetime
from typing import Any

from shop.app import Response
from tests.shop_example import PACKER, SUPPORT, ExampleShop

ORDER: dict[str, Any] = {"customer": "kim@example.com", "items": {"mug": 2, "tray": 1}, "delivery": "standard"}
SET = {**ORDER, "items": {"tea-set": 2, "mug": 1}}


class OrderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.shop = ExampleShop()
        self.stock = self.shop.store.stock

    def place(self, order: dict[str, Any]) -> Response:
        return self.shop.app.handle(PACKER, "POST /orders", order)

    def test_an_order_charges_the_customer_and_takes_stock(self) -> None:
        response = self.place(ORDER)

        self.assertEqual(response.body, {"order_id": "A1001", "total_cents": 5900})
        self.assertEqual(self.shop.gateway.charges["ch_1"].amount_cents, 5900)
        self.assertEqual((self.stock.left("mug"), self.stock.left("tray")), (7, 8))
        self.assertIn("You paid $59.00.", self.shop.store.outbox.emails()[0].text)

    def test_a_coupon_is_shared_over_the_items(self) -> None:
        response = self.place({**ORDER, "coupon": "spring"})

        self.assertEqual(response.body["total_cents"], 4900)
        lines = self.shop.store.order("A1001").lines
        self.assertEqual([line.paid_cents for line in lines], [1956, 2444])

    def test_a_coupon_works_until_the_end_of_its_last_day_in_the_shop(self) -> None:
        self.shop.now = datetime(2026, 3, 31, 15, 59, tzinfo=UTC)
        self.assertEqual(self.place({**ORDER, "coupon": "SPRING"}).status, 200)

        self.shop.now = datetime(2026, 3, 31, 16, 0, tzinfo=UTC)
        self.assertEqual(self.place({**ORDER, "coupon": "SPRING"}).status, 409)

    def test_a_refused_charge_leaves_no_order(self) -> None:
        self.shop.gateway.is_refusing = True

        self.assertEqual(self.place(ORDER).status, 409)
        self.assertEqual(self.stock.left("mug"), 9)
        self.assertEqual(self.shop.store.outbox.emails(), [])

    def test_a_set_is_packed_from_its_parts(self) -> None:
        self.place(SET)

        slip = self.shop.app.handle(PACKER, "GET /orders/slip", {"order_id": "A1001"})
        self.assertEqual(slip.body["rows"], ["5 x Mug", "2 x Teapot"])
        self.assertEqual((self.stock.left("mug"), self.stock.left("pot")), (4, 7))

    def test_a_set_needs_its_parts_in_stock(self) -> None:
        response = self.place({**ORDER, "items": {"tea-set": 4, "mug": 2}})

        self.assertEqual(response.body, {"error": "Only 9 of mug left."})

    def test_a_quantity_below_one_is_refused(self) -> None:
        self.assertEqual(self.place({**ORDER, "items": {"mug": 0}}).status, 409)
        self.assertEqual(self.place({**ORDER, "items": {"mug": -1, "tray": 1}}).status, 409)

    def test_cancelling_pays_back_and_returns_the_stock(self) -> None:
        self.place(SET)
        cancel = {"order_id": "A1001"}

        self.assertEqual(self.shop.app.handle(PACKER, "POST /orders/cancel", cancel).status, 403)
        self.assertEqual(self.shop.app.handle(SUPPORT, "POST /orders/cancel", cancel).status, 200)
        self.assertEqual(self.shop.gateway.refunds["cancel-A1001"].amount_cents, 10700)
        self.assertEqual((self.stock.left("mug"), self.stock.left("pot")), (9, 9))

    def test_products_that_run_low_can_be_ordered_again(self) -> None:
        self.place(SET)

        response = self.shop.app.handle(PACKER, "GET /stock/reorder", {"keep": 8})

        self.assertEqual(response.body, {"units": {"mug": 4, "pot": 1}})


if __name__ == "__main__":
    unittest.main()
