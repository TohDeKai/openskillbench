"""A small world to test in: a clock that can be moved, and stand-ins for everything outside."""

from datetime import UTC, datetime, timedelta
from typing import Any

from billing import accounts, jobs, signup, subscriptions
from billing.accounts import Account
from billing.api.app import handle
from billing.api.request import Caller, Request, Response
from billing.clock import Clock
from billing.context import Context
from billing.db import connect
from billing.outside import MemoryHttp, MemoryMailer, SandboxGateway
from billing.subscriptions import Subscription

GOOD_CARD = "tok_4242"
BAD_CARD = "tok_0002"
STAFF = Caller("Ines")


class StoppedClock(Clock):
    def __init__(self, now: datetime) -> None:
        self._now = now

    def now(self) -> datetime:
        return self._now

    def move(self, **by: float) -> None:
        self._now += timedelta(**by)


class World:
    def __init__(self, start: str = "2026-03-02T12:00") -> None:
        self.clock = StoppedClock(datetime.fromisoformat(start).replace(tzinfo=UTC))
        self.gateway = SandboxGateway()
        self.mailer = MemoryMailer()
        self.http = MemoryHttp()
        self.ctx = Context(connect(), self.clock, self.gateway, self.mailer, self.http)

    def open(
        self,
        name: str = "Kiwi Trails",
        currency: str = "USD",
        zone: str = "America/Denver",
        region: str = "US",
        card: str = GOOD_CARD,
    ) -> Account:
        email = f"{name.lower().replace(' ', '.')}@example.com"
        account = accounts.open_account(self.ctx, name, email, currency, zone, region)
        return accounts.change_card(self.ctx, account.id, card, "test")

    def subscribe(
        self, account: Account, plan: str = "business", seats: int = 1, coupon: str = ""
    ) -> Subscription:
        return signup.start(self.ctx, account.id, plan, seats, "test", coupon)

    def get(self, subscription: Subscription) -> Subscription:
        return subscriptions.get(self.ctx, subscription.id)

    def pass_days(self, days: int) -> None:
        for _ in range(days):
            self.clock.move(days=1)
            jobs.run_hourly(self.ctx)

    def ask(self, route: str, caller: Caller = STAFF, **body: Any) -> Response:
        method, path = route.split(" ")
        return handle(self.ctx, Request(method, path, caller, body))
