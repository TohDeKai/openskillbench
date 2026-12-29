"""Lets customers of the pauses task do as they like for a year, and checks every day.

A review that found a problem beyond the known ones would be marked wrong, so the version with
all of them fixed must not have any.
"""

from __future__ import annotations

import csv
import io
import logging
import random
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from pauses_service import PAUSED, SOON, STARTS_AGAIN, Service, service_with

GOOD, BAD = "tok_4242", "tok_0002"
TAX = {"US": 0, "NZ": 1500, "JP": 1000, "DE": 1900}
PLACES = (
    ("USD", "Pacific/Honolulu", "US"),
    ("USD", "Pacific/Auckland", "NZ"),
    ("JPY", "Asia/Tokyo", "JP"),
    ("EUR", "Europe/Berlin", "DE"),
)
PLANS = ("solo", "team", "team-yearly", "business", "business-yearly")
HAS_ACCESS = ("trial", "active", "past_due")
PERIOD = re.compile(r", \d+ \w+ \d{4} to \d+ \w+ \d{4}$")


@dataclass
class Customer:
    account: Any
    is_quiet: bool
    subscription: Any = None
    # Counted here day by day, to compare with what the service says.
    left: int = 0
    length: int = 0
    status: str = ""
    seen_on: date = date.min
    discounts_left: int = 0
    pauses: int = 0
    notes: list[str] = field(default_factory=list)


class Year:
    def __init__(self, service: Service, seed: int) -> None:
        self.service, self.luck = service, random.Random(seed)  # noqa: S311
        self.fees: Counter[str] = Counter()
        self.done: Counter[str] = Counter()
        self.emails = 0
        service.start("2026-01-05T09:00")
        self.coupons = service.module("coupons")
        self.coupons.create(service.ctx, "THREE", 2500, 3, None)
        self.customers = [self.arrive(number) for number in range(12)]

    def arrive(self, number: int) -> Customer:
        currency, zone, region = PLACES[number % len(PLACES)]
        name = f"Customer {number}"
        account = self.service.world.open(name, currency=currency, zone=zone, region=region)
        return Customer(account, is_quiet=self.luck.random() < 0.5)

    def today(self, customer: Customer) -> date:
        zone = ZoneInfo(customer.account.zone)
        return date.fromisoformat(f"{self.service.world.clock.now().astimezone(zone):%Y-%m-%d}")

    def ask(self, route: str, customer: Customer | None = None, **body: Any) -> Any:
        """Send a request as a customer, and first as someone who must not be able to."""
        if customer and route.startswith("GET"):
            assert self.service.send(route, customer.account.id + 1).status == 403, route
        answer = self.service.send(route, customer.account.id if customer else None, **body)
        assert answer.status != 500, route
        return answer

    # What customers do.

    def sign_up(self, it: Customer) -> None:
        plan, seats = self.luck.choice(PLANS), self.luck.randint(1, 4)
        coupon = self.luck.choice(["", "THREE"])
        route = f"POST /accounts/{it.account.id}/subscriptions"
        answer = self.ask(route, it, plan=plan, seats=seats, coupon=coupon)
        if it.status in ("", "cancelled"):
            if answer.status == 402:
                return
            assert answer.status == 200
            it.subscription = self.service.module("subscriptions").get(
                self.service.ctx, answer.body["id"]
            )
            it.status = answer.body["status"]
            it.discounts_left, it.pauses = (3 if coupon else 0), 0
            it.seen_on = self.today(it)
            self.start_period(it, is_paid=it.status == "active")
        else:
            assert answer.status == 409

    def pause(self, it: Customer) -> None:
        months, note = self.luck.randint(1, 3), f"secret {self.luck.random()}"
        before = self.service.now(it.subscription)
        card_works = self.card_works(it)
        answer = self.ask(self.path(it, "pause"), it, months=months, note=note)
        if it.status != "active" or before.cancel_on:
            assert answer.status == 409
            return
        fee = self.monthly(before.plan, it) * before.seats * 1000 + 5000
        fee = fee // 10000 * months
        off = (fee * before.discount + 5000) // 10000
        due = fee - off + ((fee - off) * TAX[it.account.region] + 5000) // 10000
        if answer.status == 402:
            assert due > 0
            assert not card_works
            return
        assert answer.status == 200
        invoice = self.service.invoices(it.subscription)[0]
        assert (invoice.subtotal, invoice.discount, invoice.status) == (fee, off, "paid")
        self.fees[it.account.currency] += fee - off
        it.status = "paused"
        it.pauses += 1
        it.notes.append(note)
        self.emails += 1

    def resume(self, it: Customer) -> None:
        answer = self.ask(self.path(it, "resume"), it)
        assert answer.status == (200 if it.status == "paused" else 409)
        if it.status == "paused":
            it.status = "active"

    def cancel_now(self, it: Customer) -> None:
        before = self.service.now(it.subscription)
        credit = self.service.credit(it.subscription)
        debts = [
            found for found in self.service.invoices(it.subscription) if found.status == "open"
        ]
        answer = self.ask(self.path(it, "cancel"), it, when="now")
        if it.status == "cancelled":
            assert answer.status == 409
            return
        assert answer.status == 200
        given = self.service.credit(it.subscription) - credit
        if debts:
            assert given == sum(found.credit for found in debts)
        elif it.status == "trial":
            assert given == 0
        else:
            price = self.price(before.plan, it) * before.seats
            price -= (price * before.discount + 5000) // 10000
            days = price * it.left // it.length
            assert given == days + (days * TAX[it.account.region] + 5000) // 10000
        it.status = "cancelled"

    def cancel_later(self, it: Customer) -> None:
        answer = self.ask(self.path(it, "cancel"), it)
        assert answer.status == (200 if it.status in ("trial", "active") else 409)

    def keep(self, it: Customer) -> None:
        self.ask(self.path(it, "keep"), it)

    def change_seats(self, it: Customer) -> None:
        route = self.path(it, "seats").replace("POST", "PUT")
        self.ask(route, it, seats=self.luck.randint(1, 6))

    def change_plan(self, it: Customer) -> None:
        route = self.path(it, "plan").replace("POST", "PUT")
        answer = self.ask(route, it, plan=self.luck.choice(PLANS))
        if answer.status == 200 and it.status == "active":
            self.start_period(it, is_paid=True)

    def upload(self, it: Customer) -> None:
        body = {"units": self.luck.randint(1, 3000), "reference": str(self.luck.random())}
        answer = self.ask(self.path(it, "usage"), it, **body)
        assert answer.status == (200 if it.status in HAS_ACCESS else 409)

    def change_card(self, it: Customer) -> None:
        card = self.luck.choice([GOOD, GOOD, BAD])
        self.ask(f"PUT /accounts/{it.account.id}/card", it, card=card)

    def leave_for_good(self, it: Customer) -> None:
        """Close the account and ask to be forgotten. Another customer takes the place."""
        answer = self.ask(f"POST /accounts/{it.account.id}/close", it)
        if it.status != "cancelled":
            assert answer.status == 409
            return
        assert answer.status == 200
        self.ask(f"POST /accounts/{it.account.id}/erase")
        everything = "\n".join(self.service.ctx.db.iterdump())
        assert not [note for note in it.notes if note in everything]
        self.customers[self.customers.index(it)] = self.arrive(100 + it.account.id)

    # Helpers for the count.

    def path(self, it: Customer, action: str) -> str:
        return f"POST /subscriptions/{it.subscription.id}/{action}"

    def price(self, plan: str, it: Customer) -> int:
        return int(self.service.module("plans").PLANS[plan].prices[it.account.currency])

    def monthly(self, plan: str, it: Customer) -> int:
        return self.price(plan, it) // (12 if plan.endswith("yearly") else 1)

    def card_works(self, it: Customer) -> bool:
        return bool(
            self.service.module("accounts").get(self.service.ctx, it.account.id).card == GOOD
        )

    def start_period(self, it: Customer, is_paid: bool) -> None:
        now = self.service.now(it.subscription)
        it.length = it.left = (now.period_end - now.period_start).days
        if not is_paid:
            assert it.length == 14
            return
        assert it.length in ((365, 366) if now.plan.endswith("yearly") else (28, 29, 30, 31))
        assert now.discount == (2500 if it.discounts_left else 0)
        it.discounts_left = max(it.discounts_left - 1, 0)

    # What happens by itself.

    def hours_go_by(self) -> None:
        self.service.world.clock.move(hours=self.luck.choice([5, 7, 9, 11, 13]))
        before = {it.account.id: self.look(it) for it in self.customers if it.subscription}
        self.service.module("jobs").run_hourly(self.service.ctx)
        for it in self.customers:
            if it.subscription:
                self.follow(it, *before[it.account.id])
                self.check(it)

    def look(self, it: Customer) -> tuple[Any, int]:
        """The subscription, and how many invoices for a period its customer has had."""
        return self.service.now(it.subscription), self.periods(it)

    def periods(self, it: Customer) -> int:
        lines = self.service.ctx.db.execute(
            "SELECT l.text FROM invoice_lines l JOIN invoices i ON i.id = l.invoice_id "
            "WHERE i.subscription_id = ?",
            (it.subscription.id,),
        )
        return sum(bool(PERIOD.search(row["text"])) for row in lines)

    def follow(self, it: Customer, before: Any, periods: int) -> None:
        now, today = self.service.now(it.subscription), self.today(it)
        if it.status == "paused":
            pause = self.service.module("pauses").of_subscription(self.service.ctx, now.id)[0]
            assert now.status == ("active" if pause.resume_on <= today else "paused")
            if now.status == "active":
                self.done["came back by itself"] += 1
            days = (pause.resumed_on - it.seen_on).days if pause.resumed_on else 0
            assert days in (0, 1)
        elif it.status in HAS_ACCESS:
            it.left -= (today - it.seen_on).days
        it.seen_on = today
        if before.cancel_on and it.status in HAS_ACCESS:
            assert before.cancel_on == before.period_end
        renewals = self.periods(it) - periods
        assert renewals == (1 if self.is_due(it, before, now) else 0)
        if renewals:
            assert it.left == 0
            self.start_period(it, is_paid=True)
            self.done["renewed"] += 1
        if now.status == "cancelled" and it.status != "cancelled":
            assert it.left == 0 or it.status == "past_due"
            self.done["ended by itself"] += 1
        it.status = str(now.status)

    def is_due(self, it: Customer, before: Any, now: Any) -> bool:
        if it.status not in ("trial", "active") or before.cancel_on:
            return False
        return it.left <= 0 and now.status != "cancelled"

    def check(self, it: Customer) -> None:
        now = self.service.now(it.subscription)
        assert now.status == it.status
        if it.status in HAS_ACCESS:
            assert (now.period_end - self.today(it)).days == it.left
        assert bool(self.service.features(it.subscription)) == (it.status in HAS_ACCESS)
        assert self.coupons.periods_left(self.service.ctx, now.id) == it.discounts_left
        shown = self.ask(f"GET /accounts/{it.account.id}", it).body["subscription"]
        assert (shown is None) == (it.status == "cancelled")
        assert (shown or {}).get("renews_on") == (
            now.period_end.isoformat() if it.status in HAS_ACCESS and not now.cancel_on else None
        )
        assert len(self.ask(f"GET /subscriptions/{now.id}/pauses", it).body) == it.pauses

    def check_reports(self) -> None:
        every = self.service.module("subscriptions").everything(self.service.ctx)
        export = self.ask("GET /exports/subscriptions").body
        assert len(list(csv.reader(io.StringIO(export)))) == len(every) + 1
        expected: Counter[str] = Counter()
        for it in self.customers:
            if it.status in ("active", "past_due"):
                now = self.service.now(it.subscription)
                expected[it.account.currency] += self.monthly(now.plan, it) * now.seats
        # Someone in Auckland is a day ahead, so what happened there today counts from tomorrow.
        latest = self.service.world.clock.latest_today()
        found = self.service.module("reports.recurring").on(self.service.ctx, latest)
        assert found == dict(expected)
        fees: Counter[str] = Counter()
        for month in range(1, 13):
            for group in self.ask("GET /reports/pauses", month=f"2026-{month:02}").body:
                fees[group["currency"]] += group["fees"]
        assert fees == self.fees

    def check_emails(self, before: int) -> None:
        """Look at the emails that went out since the last look."""
        by_email = {it.account.email: it for it in self.customers}
        for to, subject, _ in self.service.world.mailer.sent[before:]:
            it = by_email.get(to)
            if it and subject == SOON:
                assert it.status in HAS_ACCESS
            if it and subject == STARTS_AGAIN:
                assert it.status == "paused"
        assert self.service.emails(PAUSED) == self.emails

    def run(self) -> None:
        actions = [self.pause, self.resume, self.cancel_later, self.keep, self.change_seats]
        actions += [self.pause, self.change_plan, self.upload, self.change_card, self.change_card]
        while self.service.world.clock.now().date() < date(2026, 12, 20):
            sent = len(self.service.world.mailer.sent)
            self.hours_go_by()
            self.check_emails(sent)
            for it in self.luck.sample(self.customers, 4):
                rare = [self.cancel_now, self.leave_for_good, self.sign_up]
                if it.is_quiet and self.luck.random() < 0.95:
                    continue
                action = self.luck.choice([*actions * 2, *rare] if it.subscription else rare[2:])
                action(it)
                self.done[action.__name__] += 1
                if it.subscription:
                    self.check(it)
            self.check_reports()


def live_a_year(
    bugs: tuple[str, ...],
    seed: int,
    folder: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> Year:
    with caplog.at_level(logging.ERROR, "billing"):
        year = Year(service_with(bugs, folder, monkeypatch), seed)
        year.run()
    assert not caplog.records
    return year


@pytest.mark.parametrize("seed", range(4))
def test_nothing_goes_wrong_in_a_busy_year_without_the_bugs(
    seed: int, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    year = live_a_year((), seed, tmp_path / "service", monkeypatch, caplog)

    assert min(year.done[name] for name in ("pause", "resume", "renewed", "cancel_now")) > 5
    assert year.done["came back by itself"] > 0
