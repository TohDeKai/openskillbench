"""Proof that the answers of the refunds task are right.

Every bug is shown twice: the code under review gives the wrong result, and the same code with only
that bug fixed gives the right one.
"""

from __future__ import annotations

import importlib
import re
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from openskillsbench.model import Place
from openskillsbench.tasks import load_task, make_workspace

TASK = load_task("refunds")
SHIPPED = datetime(2026, 3, 30, 9, tzinfo=UTC)
CROSS_FILE = {
    "role-check-ignored": "shop/staff.py",
    "shipping-fee-in-dollars": "shop/models.py",
    "reference-reused": "shop/payments.py",
}

type Edit = tuple[str, str, str]


class Shop:
    """The project in a folder, with one shipped order of 3 mugs and 1 tray."""

    def __init__(self, folder: Path, monkeypatch: pytest.MonkeyPatch, discount: int = 0) -> None:
        for name in [name for name in sys.modules if name.partition(".")[0] == "shop"]:
            del sys.modules[name]
        monkeypatch.syspath_prepend(folder)
        self.modules = {
            name: importlib.import_module(f"shop.{name}")
            for name in ("app", "payments", "reports", "staff", "store")
        }
        self.now = SHIPPED
        self.store = self.modules["store"].Store({"mug": 1200, "tray": 3000}, {"mug": 9, "tray": 9})
        self.gateway = self.modules["payments"].SandboxGateway()
        self.app = self.modules["app"].App(self.store, self.gateway, lambda: self.now)
        items = {"mug": 3, "tray": 1}
        order = {"customer": "kim", "items": items, "delivery": "standard"}
        self.send("POST /orders", {**order, "discount_percent": discount})
        self.send("POST /orders/ship", {"order_id": "A1001"})

    def send(self, route: str, body: dict[str, Any], role: str = "MANAGER") -> Any:
        staff = self.modules["staff"]
        return self.app.handle(staff.Staff("Lena", staff.Role[role]), route, body)

    def refund(self, items: dict[str, int], role: str = "MANAGER") -> Any:
        body = {"order_id": "A1001", "items": items, "reason": "Chipped"}
        return self.send("POST /orders/refund", body, role)

    def revenue(self, month: int) -> Any:
        return self.modules["reports"].monthly_revenue(self.store, 2026, month)


@dataclass(frozen=True)
class Proof:
    observe: Callable[[Shop], object]
    wrong: object
    right: object
    fix: tuple[Edit, ...]


def stock_after_a_refused_refund(shop: Shop) -> object:
    shop.gateway.is_refusing = True
    refused = shop.refund({"mug": 1})
    return refused.status, shop.store.stock("mug")


def third_refund_asks_for_more_than_is_left(shop: Shop) -> object:
    shop.refund({"mug": 1})
    shop.refund({"mug": 1})
    return shop.refund({"mug": 2}).status


def march_and_april_after_a_refund_in_april(shop: Shop) -> object:
    shop.now = SHIPPED + timedelta(days=10)
    shop.refund({"mug": 1})
    return shop.revenue(3), shop.revenue(4)


def packer_asks_for_a_refund(shop: Shop) -> object:
    return shop.refund({"mug": 1}, role="PACKER").status, len(shop.gateway.refunds)


def amount_for_the_whole_order(shop: Shop) -> object:
    return shop.refund({"mug": 3, "tray": 1}).body["amount_cents"]


def money_moved_by_two_refunds(shop: Shop) -> object:
    shop.refund({"mug": 1})
    shop.refund({"tray": 1})
    return sum(receipt.amount_cents for receipt in shop.gateway.refunds.values())


RESTOCK = """    for line in lines:
        store.return_stock(line.sku, line.quantity)
"""
PAY = "    receipt = _pay_back(gateway, order, amount_cents)\n"
COUNT_LATEST = """        return {
            line.sku: line.quantity
            for refund in self.refunds_for(order_id)
            for line in refund.lines
        }
"""
COUNT_ALL = """        refunds = self.refunds_for(order_id)
        lines = [line for refund in refunds for line in refund.lines]
        return {
            sku: sum(line.quantity for line in lines if line.sku == sku)
            for sku in {line.sku for line in lines}
        }
"""
BY_ORDER_MONTH = """        for order in _orders_placed_in(store, year, month)
        for refund in store.refunds_for(order.id)
"""
BY_REFUND_MONTH = """        for order in store.orders()
        for refund in store.refunds_for(order.id)
        if (refund.refunded_at.year, refund.refunded_at.month) == (year, month)
"""

PROOFS = {
    "restock-before-payment": Proof(
        stock_after_a_refused_refund,
        wrong=(409, 7),
        right=(409, 6),
        fix=(("shop/refunds.py", RESTOCK, ""), ("shop/refunds.py", PAY, PAY + RESTOCK)),
    ),
    "earlier-refunds-overwritten": Proof(
        third_refund_asks_for_more_than_is_left,
        wrong=200,
        right=409,
        fix=(("shop/store.py", COUNT_LATEST, COUNT_ALL),),
    ),
    "refund-in-wrong-month": Proof(
        march_and_april_after_a_refund_in_april,
        wrong=(5900, 0),
        right=(7100, -1200),
        fix=(("shop/reports.py", BY_ORDER_MONTH, BY_REFUND_MONTH),),
    ),
    "role-check-ignored": Proof(
        packer_asks_for_a_refund,
        wrong=(200, 1),
        right=(403, 0),
        fix=(
            (
                "shop/app.py",
                "    check_role(staff, Role.MANAGER)\n",
                "    if not check_role(staff, Role.MANAGER):\n"
                '        raise NotAllowed("Only managers can refund.")\n',
            ),
        ),
    ),
    "shipping-fee-in-dollars": Proof(
        amount_for_the_whole_order,
        wrong=6605,
        right=7100,
        fix=(("shop/refunds.py", "+ order.shipping_fee\n", "+ order.shipping_fee * 100\n"),),
    ),
    "reference-reused": Proof(
        money_moved_by_two_refunds,
        wrong=1200,
        right=4200,
        fix=(
            (
                "shop/refunds.py",
                'reference=f"refund-{order.id}"',
                "reference=reference",
            ),
            (
                "shop/refunds.py",
                "amount_cents: int) -> Receipt",
                "amount_cents: int, reference: str) -> Receipt",
            ),
            (
                "shop/refunds.py",
                "_pay_back(gateway, order, amount_cents)\n",
                "_pay_back(gateway, order, amount_cents, store.next_refund_id(order.id))\n",
            ),
        ),
    ),
}


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "project"
    make_workspace(TASK, folder)
    return folder


def git(folder: Path, *arguments: str) -> str:
    return subprocess.run(
        ["git", *arguments], cwd=folder, check=True, capture_output=True, text=True
    ).stdout


def apply(folder: Path, edits: tuple[Edit, ...]) -> None:
    for file, old, new in edits:
        text = (folder / file).read_text()
        assert text.count(old) == 1, f"{old!r} is not in {file} exactly once"
        (folder / file).write_text(text.replace(old, new))


def changed_lines(folder: Path) -> dict[str, set[int]]:
    """The added and edited lines of the change, by file."""
    lines: dict[str, set[int]] = {}
    file = ""
    for row in git(folder, "diff", "--unified=0", "main...HEAD").splitlines():
        if row.startswith("+++ b/"):
            file = row.removeprefix("+++ b/")
        elif match := re.match(r"@@ .* \+(\d+)(?:,(\d+))? @@", row):
            first, count = int(match[1]), int(match[2] or 1)
            lines.setdefault(file, set()).update(range(first, first + count))
    return lines


def span(place: Place) -> set[int]:
    return set(range(place.first, place.last + 1))


def run_project_tests(folder: Path) -> str:
    done = subprocess.run(
        [sys.executable, "-m", "unittest"], cwd=folder, capture_output=True, text=True
    )
    assert done.returncode == 0, done.stderr
    return done.stderr


def test_the_task_has_six_bugs_and_two_look_alikes() -> None:
    assert len(TASK.bugs) == 6
    assert len(TASK.look_alikes) == 2
    assert {bug.id for bug in TASK.bugs} == set(PROOFS)


@pytest.mark.parametrize("bug", PROOFS)
def test_the_change_does_the_wrong_thing(
    bug: str, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert PROOFS[bug].observe(Shop(project, monkeypatch)) == PROOFS[bug].wrong


@pytest.mark.parametrize("bug", PROOFS)
def test_fixing_only_that_bug_gives_the_right_result(
    bug: str, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    apply(project, PROOFS[bug].fix)

    assert PROOFS[bug].observe(Shop(project, monkeypatch)) == PROOFS[bug].right


@pytest.mark.parametrize("bug", PROOFS)
def test_the_answers_point_at_the_lines_the_fix_edits(bug: str, project: Path) -> None:
    file, old, _ = PROOFS[bug].fix[0]
    before_it = (project / file).read_text().partition(old)[0]
    first = before_it.count("\n") + 1
    edited = set(range(first, first + max(old.count("\n"), 1)))
    places = next(item for item in TASK.bugs if item.id == bug).places

    assert any(place.file == file and edited & span(place) for place in places)


def test_with_all_six_fixed_everything_is_right(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The reference fix goes first, because the restock fix moves the line it edits.
    pay_with_reference = PROOFS["reference-reused"].fix[2][2]
    for bug in ("role-check-ignored", "earlier-refunds-overwritten", "refund-in-wrong-month"):
        apply(project, PROOFS[bug].fix)
    apply(project, PROOFS["shipping-fee-in-dollars"].fix + PROOFS["reference-reused"].fix)
    apply(
        project,
        (
            ("shop/refunds.py", RESTOCK, ""),
            ("shop/refunds.py", pay_with_reference, pay_with_reference + RESTOCK),
        ),
    )

    for proof in PROOFS.values():
        assert proof.observe(Shop(project, monkeypatch)) == proof.right
    run_project_tests(project)


def test_the_discount_is_already_in_the_refund(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shop = Shop(project, monkeypatch, discount=25)

    assert shop.gateway.charges["ch_1"].amount_cents == 3 * 900 + 2250 + 500
    assert shop.refund({"mug": 2}).body["amount_cents"] == 2 * 900


def test_refund_numbers_do_not_repeat(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    shop = Shop(project, monkeypatch)

    shop.gateway.is_refusing = True
    refused = shop.refund({"mug": 1})
    shop.gateway.is_refusing = False
    first = shop.refund({"mug": 1})
    second = shop.refund({"tray": 1})

    assert refused.status == 409
    assert [first.body["refund_id"], second.body["refund_id"]] == ["A1001-R1", "A1001-R2"]
    assert [refund.id for refund in shop.store.refunds_for("A1001")] == ["A1001-R1", "A1001-R2"]


@pytest.mark.parametrize("item", TASK.bugs + TASK.look_alikes, ids=lambda item: item.id)
def test_every_place_is_in_the_change(item: Any, project: Path) -> None:
    changed = changed_lines(project)

    for place in item.places:
        assert span(place) <= changed[place.file]


def test_three_bugs_need_a_file_the_change_does_not_touch(project: Path) -> None:
    untouched = set(git(project, "ls-files", "shop").split()) - set(changed_lines(project))

    named = {bug.id: [file for file in untouched if file in bug.why] for bug in TASK.bugs}

    assert {bug: files[0] for bug, files in named.items() if files} == CROSS_FILE


@pytest.mark.parametrize("item", TASK.bugs + TASK.look_alikes, ids=lambda item: item.id)
def test_every_name_in_an_explanation_is_in_the_project(item: Any, project: Path) -> None:
    files = git(project, "ls-files").split()
    text = "\n".join([*files, *((project / file).read_text() for file in files)])

    for name in re.findall(r"\w+(?:[_/.]\w+)+", item.why):
        assert name in text


def test_the_projects_own_tests_pass_before_and_after(project: Path) -> None:
    assert "Ran 8 tests" in run_project_tests(project)

    git(project, "checkout", "--quiet", "main")

    assert "Ran 4 tests" in run_project_tests(project)


def test_nothing_in_the_workspace_gives_the_answers_away(project: Path) -> None:
    history = git(project, "log", "--all", "--patch", "--name-only", "--format=%B")
    everything = history + git(project, "log", "--all", "--patch", "--format=%B")

    assert "shop/refunds.py" in history
    assert "json" not in everything
    for item in TASK.bugs + TASK.look_alikes:
        for secret in (item.id, item.title, item.why):
            assert secret not in everything
    assert not re.search(r"\b(bugs?|planted|todo|fixme|hack)\b", everything, re.I)


def test_the_prompt_gives_nothing_away() -> None:
    assert "findings.json" in TASK.prompt
    assert not re.search(r"\b(skills?|planted|six|6|benchmark|look-alikes?)\b", TASK.prompt, re.I)
    assert not any(place.file in TASK.prompt for bug in TASK.bugs for place in bug.places)
