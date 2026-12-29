from __future__ import annotations

import importlib
import random
from collections import Counter
from collections.abc import Callable, Collection
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from task_project import (
    all_bugs,
    build,
    changed_files,
    forget,
    git,
    situations,
    with_bugs,
)

MONDAY = datetime(2026, 3, 2, 4, tzinfo=UTC)
ALL_ITEMS = {"mug": 3, "pot": 1, "tray": 1, "tea-set": 1}
CROSS_FILE = {
    "retry-pays-twice": "shop/payments.py",
    "set-parts-not-returned": "shop/catalog.py",
    "refund-tax-off-by-a-cent": "shop/money.py",
    "week-of-eight-days": "shop/days.py",
    "report-changes-the-count": "shop/tally.py",
}


class Shop:
    def __init__(self, folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        forget("shop")
        monkeypatch.syspath_prepend(folder)
        self.modules = {
            name: importlib.import_module(f"shop.{name}")
            for name in ("app", "catalog", "coupons", "payments", "reports", "staff", "store")
        }
        product, coupon = self.modules["catalog"].Product, self.modules["coupons"].Coupon
        self.products = {
            "mug": product("Mug", 1200),
            "pot": product("Teapot", 2500),
            "tray": product("Tray", 3000),
            "tea-set": product("Tea set", 4500, parts={"pot": 1, "mug": 2}),
        }
        coupons = [coupon("SEVEN", 700, for_items_from_cents=2000, last_day=date(2027, 1, 1))]
        self.units = {"mug": 999, "pot": 999, "tray": 999}
        self.store = self.modules["store"].Store(self.products, self.units, coupons)
        self.gateway = self.modules["payments"].SandboxGateway()
        self.app = self.modules["app"].App(self.store, self.gateway, lambda: self.now)
        self.now = MONDAY

    def send(self, route: str, role: str = "MANAGER", **body: object) -> Any:
        staff = self.modules["staff"]
        return self.app.handle(staff.Staff("Lena", staff.Role[role]), route, body)

    def ship(self, items: dict[str, int], **more: str) -> str:
        order = {"customer": "kim", "items": items, "delivery": "standard", **more}
        order_id = self.send("POST /orders", **order).body["order_id"]
        self.send("POST /orders/ship", order_id=order_id)
        return str(order_id)

    def refund(self, order_id: str, items: dict[str, int], role: str = "MANAGER") -> Any:
        body = {"order_id": order_id, "items": items, "reason": "changed mind"}
        return self.send("POST /orders/refund", role, **body)

    def left(self) -> dict[str, int]:
        return {sku: self.store.stock.left(sku) for sku in self.products}

    def paid_back(self) -> int:
        return sum(receipt.amount_cents for receipt in self.gateway.refunds.values())

    def best_sellers(self) -> dict[str, int]:
        return dict(self.modules["reports"].best_sellers(self.store, 9))


@dataclass(frozen=True)
class Proof:
    observe: Callable[[Shop], object]
    wrong: object
    right: object


def support_pays_back_55_dollars_in_two_steps(shop: Shop) -> object:
    order = shop.ship(ALL_ITEMS)
    return [shop.refund(order, {sku: 1}, role="SUPPORT").status for sku in ("tray", "pot")]


def staff_ask_again_after_no_answer(shop: Shop) -> object:
    order = shop.ship(ALL_ITEMS)
    shop.gateway.is_slow = True
    first = shop.refund(order, {"mug": 1}).status
    shop.gateway.is_slow = False
    shop.now += timedelta(minutes=1)
    return first, shop.refund(order, {"mug": 1}).status, shop.paid_back()


def stock_after_a_set_comes_back(shop: Shop) -> object:
    shop.refund(shop.ship({"tea-set": 1}), {"tea-set": 1})
    return shop.left()


def tax_on_a_sale_and_its_refund(shop: Shop) -> object:
    shop.refund(shop.ship({"pot": 1}, delivery="express"), {"pot": 1})
    return [entry.tax_cents for entry in shop.store.books.entries(date.min, date.max)]


def two_weeks_after_a_refund_on_the_second_monday(shop: Shop) -> object:
    order = shop.ship(ALL_ITEMS)
    shop.now += timedelta(days=7)
    shop.refund(order, {"mug": 1})
    weekly_refunds = shop.modules["reports"].weekly_refunds
    return [weekly_refunds(shop.store, monday) for monday in (date(2026, 3, 2), date(2026, 3, 9))]


def best_sellers_opened_twice(shop: Shop) -> object:
    shop.refund(shop.ship({"mug": 3}), {"mug": 1})
    return shop.best_sellers(), shop.best_sellers()


RETURNED = "{line.sku: line.quantity for line in refund.lines}"
PROOFS = {
    "support-limit-per-refund": Proof(
        support_pays_back_55_dollars_in_two_steps,
        wrong=[200, 200],
        right=[200, 403],
    ),
    "retry-pays-twice": Proof(
        staff_ask_again_after_no_answer,
        wrong=(409, 200, 2400),
        right=(409, 200, 1200),
    ),
    "set-parts-not-returned": Proof(
        stock_after_a_set_comes_back,
        wrong={"mug": 997, "pot": 998, "tray": 999, "tea-set": 1},
        right={"mug": 999, "pot": 999, "tray": 999, "tea-set": 0},
    ),
    "refund-tax-off-by-a-cent": Proof(
        tax_on_a_sale_and_its_refund,
        wrong=[666, -667],
        right=[666, -666],
    ),
    "week-of-eight-days": Proof(
        two_weeks_after_a_refund_on_the_second_monday,
        wrong=[(1, 1200), (1, 1200)],
        right=[(0, 0), (1, 1200)],
    ),
    "report-changes-the-count": Proof(
        best_sellers_opened_twice,
        wrong=({"mug": 2}, {"mug": 1}),
        right=({"mug": 2}, {"mug": 2}),
    ),
}


def shop_with(bugs: Collection[str], folder: Path, monkeypatch: pytest.MonkeyPatch) -> Shop:
    return Shop(build("refunds", bugs, folder), monkeypatch)


@pytest.mark.parametrize("bug", PROOFS)
def test_the_bug_does_the_wrong_thing_and_the_fix_the_right_one(
    bug: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name, (planted, is_there) in situations(bug, PROOFS).items():
        shop = shop_with(planted, tmp_path / name, monkeypatch)
        expected = PROOFS[bug].wrong if is_there else PROOFS[bug].right
        assert PROOFS[bug].observe(shop) == expected, name


def test_every_bug_has_a_proof() -> None:
    assert set(PROOFS) == set(all_bugs("refunds"))


def trade(shop: Shop, chance: random.Random) -> dict[str, dict[str, int]]:
    """Take 300 orders and returns, and give the units that customers kept of each order."""
    kept: dict[str, dict[str, int]] = {}
    for _ in range(300):
        shop.now += timedelta(hours=chance.randint(0, 2))
        if chance.random() < 0.3 or not kept:
            items = {sku: chance.randint(1, 3) for sku in chance.sample(sorted(shop.products), 2)}
            kept[shop.ship(items, **chance.choice(({}, {"coupon": "seven"})))] = items
            continue
        order, role = chance.choice(sorted(kept)), chance.choice(("SUPPORT", "MANAGER"))
        sku, units = chance.choice(sorted(shop.products)), chance.randint(0, 3)
        shop.gateway.is_slow = chance.random() < 0.2
        reply = shop.refund(order, {sku: units}, role)
        if shop.gateway.is_slow:
            shop.gateway.is_slow = False
            shop.now += timedelta(minutes=1)
            reply = shop.refund(order, {sku: units}, role)
        is_possible = 0 < units <= kept[order].get(sku, 0)
        paid = sum(refund.amount_cents for refund in shop.store.refunds_for(order))
        if reply.status == 200:
            kept[order] = {**kept[order], sku: kept[order][sku] - units}
            assert is_possible
            assert role == "MANAGER" or paid <= 5000
        else:
            assert reply.status == (403 if is_possible and role == "SUPPORT" else 409)
        if not any(kept[order].values()):
            assert paid == shop.store.order(order).total_cents
    return kept


@pytest.mark.parametrize("seed", range(5))
def test_with_all_six_fixed_a_busy_month_adds_up(
    seed: int, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A review that found a seventh bug would be marked wrong, so there must not be one."""
    shop = shop_with((), tmp_path / "shop", monkeypatch)

    kept = trade(shop, random.Random(seed))  # noqa: S311

    store, reports = shop.store, shop.modules["reports"]
    refunds, back = store.refunds(), shop.paid_back()
    taken = sum(receipt.amount_cents for receipt in shop.gateway.charges.values())
    entries = store.books.entries(date.min, date.max)
    assert len(refunds) > 20
    assert back == sum(refund.amount_cents for refund in refunds)
    assert sum(entry.amount_cents for entry in entries) == taken - back
    assert all(abs(entry.tax_cents) == abs(entry.amount_cents) // 6 for entry in entries)
    units = sum((Counter(items) for items in kept.values()), Counter[str]())
    assert shop.best_sellers() == shop.best_sellers() == units
    out = store.catalog.to_pack(units)
    assert shop.left() == {sku: shop.units.get(sku, 0) - out.get(sku, 0) for sku in shop.products}
    mondays = [MONDAY.date() + timedelta(days=7 * week) for week in range(9)]
    weekly = [reports.weekly_refunds(store, monday) for monday in mondays]
    assert (sum(count for count, _ in weekly), sum(cents for _, cents in weekly)) == (
        len(refunds),
        back,
    )
    assert len(store.outbox.emails()) == 2 * len(kept) + len(refunds)


def test_items_that_come_back_one_by_one_add_up_to_what_was_paid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shop = shop_with(PROOFS, tmp_path / "shop", monkeypatch)
    order = shop.ship({"mug": 3, "tray": 2}, coupon="SEVEN")
    assert [line.paid_cents % line.quantity for line in shop.store.order(order).lines] != [0, 0]

    for sku in ("mug", "tray", "mug", "tray", "mug"):
        shop.now += timedelta(minutes=1)
        assert shop.refund(order, {sku: 1}).status == 200

    assert shop.paid_back() == shop.gateway.charges["ch_1"].amount_cents == 3600 + 6000 - 700 + 500


def test_a_packer_cannot_refund(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    shop = shop_with(PROOFS, tmp_path / "shop", monkeypatch)

    assert shop.refund(shop.ship({"mug": 1}), {"mug": 1}, role="PACKER").status == 403
    assert shop.paid_back() == 0


def test_five_bugs_need_a_file_the_change_does_not_touch(tmp_path: Path) -> None:
    project = build("refunds", PROOFS, tmp_path / "project")
    untouched = set(git(project, "ls-files", "shop").split()) - changed_files(project)
    bugs = with_bugs("refunds", PROOFS).bugs

    named = {bug.id: [file for file in untouched if file in bug.why] for bug in bugs}

    assert {bug: files[0] for bug, files in named.items() if files} == CROSS_FILE
