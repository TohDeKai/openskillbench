"""Runs the billing service of the pauses task, with the bugs that a test asks for."""

from __future__ import annotations

import importlib
from collections.abc import Collection
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from task_project import build, forget

SOON = "Your subscription renews soon"
PAUSED = "Your subscription is paused"
STARTS_AGAIN = "Your subscription starts again soon"


class Service:
    def __init__(self, folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        for package in ("billing", "tests"):
            forget(package)
        monkeypatch.syspath_prepend(folder)
        self._world_module = importlib.import_module("tests.world")
        self.start("2026-04-01T12:00")

    def start(self, moment: str) -> None:
        self.world = self._world_module.World(moment)
        self.ctx = self.world.ctx

    def module(self, name: str) -> Any:
        return importlib.import_module(f"billing.{name}")

    def customer(
        self, name: str = "Kiwi Trails", plan: str = "business", coupon: str = "", **more: Any
    ) -> Any:
        """Open an account with a subscription that is paid for, and return the subscription."""
        return self.world.subscribe(self.world.open(name, **more), plan, coupon=coupon)

    def send(self, route: str, account_id: int | None = None, **body: Any) -> Any:
        caller = self.module("api.request").Caller("Lena", account_id)
        return self.world.ask(route, caller, **body)

    def pause(self, subscription: Any, months: int = 1, note: str = "") -> int:
        route = f"POST /subscriptions/{subscription.id}/pause"
        return int(self.send(route, months=months, note=note).status)

    def resume(self, subscription: Any) -> int:
        return int(self.send(f"POST /subscriptions/{subscription.id}/resume").status)

    def cancel(self, subscription: Any, when: str = "now") -> int:
        return int(self.send(f"POST /subscriptions/{subscription.id}/cancel", when=when).status)

    def days(self, count: int) -> None:
        self.world.pass_days(count)

    def now(self, subscription: Any) -> Any:
        return self.world.get(subscription)

    def invoices(self, subscription: Any) -> list[Any]:
        """The invoices of a customer, with the newest first."""
        found = self.module("invoices").of_account(self.ctx, subscription.account_id)
        return list(found)

    def credit(self, subscription: Any) -> int:
        return int(self.module("credits").balance(self.ctx, subscription.account_id))

    def features(self, subscription: Any) -> tuple[str, ...]:
        found = self.module("entitlements").features(self.ctx, subscription.account_id)
        return tuple(found)

    def recurring(self) -> dict[str, int]:
        today: date = self.world.clock.now().date()
        return dict(self.module("reports.recurring").on(self.ctx, today))

    def emails(self, subject: str) -> int:
        return int(self.world.mailer.subjects().count(subject))


def service_with(bugs: Collection[str], folder: Path, monkeypatch: pytest.MonkeyPatch) -> Service:
    return Service(build("pauses", bugs, folder), monkeypatch)
