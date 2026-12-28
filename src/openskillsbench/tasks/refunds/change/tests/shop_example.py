"""A small shop for the tests."""

from datetime import UTC, date, datetime

from shop.app import App
from shop.catalog import Product
from shop.coupons import Coupon
from shop.payments import SandboxGateway
from shop.staff import Role, Staff
from shop.store import Store

PACKER = Staff("Ines", Role.PACKER)
SUPPORT = Staff("Omar", Role.SUPPORT)
MANAGER = Staff("Lena", Role.MANAGER)

PRODUCTS = {
    "mug": Product("Mug", 1200),
    "pot": Product("Teapot", 2500),
    "tray": Product("Tray", 3000),
    "tea-set": Product("Tea set", 4500, parts={"pot": 1, "mug": 2}),
}
COUPONS = [Coupon("SPRING", 1000, for_items_from_cents=5000, last_day=date(2026, 3, 31))]
MONDAY_NOON = datetime(2026, 3, 2, 4, tzinfo=UTC)


class ExampleShop:
    def __init__(self) -> None:
        self.now = MONDAY_NOON
        self.store = Store(PRODUCTS, {"mug": 9, "pot": 9, "tray": 9}, COUPONS)
        self.gateway = SandboxGateway()
        self.app = App(self.store, self.gateway, lambda: self.now)

    def place(self, **items: int) -> str:
        order = {"customer": "kim@example.com", "items": items, "delivery": "standard"}
        order_id = self.app.handle(PACKER, "POST /orders", order).body["order_id"]
        assert isinstance(order_id, str)
        return order_id

    def ship(self, order_id: str) -> None:
        self.app.handle(PACKER, "POST /orders/ship", {"order_id": order_id})
