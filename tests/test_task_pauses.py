"""Proves each bug that can be planted in the pauses task, by using the service."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from pauses_service import PAUSED, SOON, STARTS_AGAIN, Service, service_with
from task_project import all_bugs, build, changed_files, git, situations, with_bugs

from openskillsbench.scoring import score_review


@dataclass(frozen=True)
class Proof:
    observe: Callable[[Service], object]
    wrong: object
    right: object


def days_bought_with_the_next_renewal(service: Service) -> int:
    customer = service.customer()
    service.days(5)
    service.pause(customer)
    service.days(10)
    service.resume(customer)
    renews_on = service.now(customer).period_end
    service.days(25)
    period = service.now(customer)
    assert period.period_start == renews_on
    return int((period.period_end - period.period_start).days)


def days_given_back_in_auckland(service: Service) -> int:
    service.start("2026-04-01T22:00")
    customer = service.customer(zone="Pacific/Auckland")
    paid_until = customer.period_end
    service.pause(customer)
    service.days(10)
    service.resume(customer)
    return int((service.now(customer).period_end - paid_until).days)


def pausing_after_a_planned_end(service: Service) -> tuple[int, str]:
    customer = service.customer()
    service.cancel(customer, when="end")
    service.days(20)
    answer = service.pause(customer)
    service.days(31)
    # Ten paid days were left. Without a pause, the subscription has ended by now anyway.
    return answer, str(service.now(customer).status) if answer == 200 else "refused"


def credit_after_cancelling_a_pause(service: Service) -> int:
    customer = service.customer()
    service.days(10)
    service.pause(customer, months=2)
    service.days(40)
    service.cancel(customer)
    return service.credit(customer)


def after_cancelling_a_pause(service: Service) -> tuple[str, bool]:
    customer = service.customer()
    service.pause(customer)
    service.cancel(customer)
    before = len(service.invoices(customer))
    service.days(70)
    return str(service.now(customer).status), len(service.invoices(customer)) > before


def emails_about_two_pauses(service: Service) -> int:
    customer = service.customer()
    for _ in range(2):
        service.pause(customer)
        service.days(3)
        service.resume(customer)
        service.days(1)
    return service.emails(PAUSED)


def revenue_while_paused(service: Service) -> dict[str, int]:
    customer = service.customer()
    service.days(1)
    service.pause(customer)
    return service.recurring()


def fee_for_a_yearly_plan(service: Service) -> int:
    customer = service.customer(plan="team-yearly")
    service.pause(customer)
    return int(service.invoices(customer)[0].subtotal)


def discounted_periods_after_a_pause(service: Service) -> int:
    service.module("coupons").create(service.ctx, "SPRING", 2000, 3, None)
    customer = service.customer(coupon="SPRING")
    service.pause(customer)
    return int(service.module("coupons").periods_left(service.ctx, customer.id))


def pausing_with_a_bad_card(service: Service) -> tuple[int, str]:
    customer = service.customer()
    service.send(f"PUT /accounts/{customer.account_id}/card", card="tok_0002")
    return service.pause(customer), str(service.now(customer).status)


def a_strangers_view(service: Service) -> int:
    customer, stranger = service.customer(), service.customer("Fjord")
    service.pause(customer, note="Knee surgery")
    route = f"GET /subscriptions/{customer.id}/pauses"
    return int(service.send(route, stranger.account_id).status)


def reminders_while_paused(service: Service) -> int:
    customer = service.customer()
    service.pause(customer, months=2)
    service.days(35)
    return service.emails(SOON)


def signing_up_while_paused(service: Service) -> int:
    customer = service.customer()
    service.pause(customer)
    route = f"POST /accounts/{customer.account_id}/subscriptions"
    return int(service.send(route, plan="team", seats=1).status)


def access_during_and_after_a_pause(service: Service) -> tuple[bool, bool]:
    customer, asked_while_away = service.customer(), service.customer("Fjord")
    service.features(customer)
    for each in (customer, asked_while_away):
        service.pause(each)
    has_access = bool(service.features(customer)), bool(service.features(asked_while_away))
    service.days(3)
    service.resume(asked_while_away)
    assert not has_access[1]
    return has_access[0], bool(service.features(asked_while_away))


def the_export(service: Service) -> int:
    service.pause(service.customer())
    return int(service.send("GET /exports/subscriptions").status)


def the_report_on_pauses(service: Service) -> list[tuple[int, int]]:
    for name, currency in (("Kiwi Trails", "USD"), ("Fuji Walks", "JPY")):
        service.pause(service.customer(name, currency=currency))
    groups = service.send("GET /reports/pauses", month="2026-04").body
    return sorted((group["pauses"], group["fees"]) for group in groups)


def announcements_after_coming_back_early(service: Service) -> int:
    customer = service.customer()
    service.pause(customer, months=2)
    service.days(5)
    service.resume(customer)
    service.days(60)
    return service.emails(STARTS_AGAIN)


def a_note_after_erasing(service: Service) -> list[str]:
    customer = service.customer()
    service.pause(customer, note="Knee surgery")
    service.cancel(customer)
    for step in ("close", "erase"):
        assert service.send(f"POST /accounts/{customer.account_id}/{step}").status == 200
    return [row["note"] for row in service.ctx.db.execute("SELECT note FROM pauses")]


PROOFS = {
    "billing-day-stays": Proof(days_bought_with_the_next_renewal, 21, 31),
    "resume-date-in-utc": Proof(days_given_back_in_auckland, 9, 10),
    "planned-end-ignored": Proof(pausing_after_a_planned_end, (200, "cancelled"), (409, "refused")),
    "credit-counts-from-today": Proof(credit_after_cancelling_a_pause, 0, 4000),
    "cancelled-comes-back": Proof(after_cancelling_a_pause, ("active", True), ("cancelled", False)),
    "second-pause-email-dropped": Proof(emails_about_two_pauses, 1, 2),
    "pause-not-in-history": Proof(revenue_while_paused, {"USD": 6000}, {}),
    "yearly-fee-too-high": Proof(fee_for_a_yearly_plan, 2700, 225),
    "fee-uses-up-coupon": Proof(discounted_periods_after_a_pause, 1, 2),
    "declined-fee-ignored": Proof(pausing_with_a_bad_card, (200, "paused"), (402, "active")),
    "strangers-see-pauses": Proof(a_strangers_view, 200, 403),
    "renewal-reminder-while-paused": Proof(reminders_while_paused, 1, 0),
    "paused-is-not-live": Proof(signing_up_while_paused, 200, 409),
    "access-kept-in-cache": Proof(access_during_and_after_a_pause, (True, False), (False, True)),
    "export-fails": Proof(the_export, 500, 200),
    "report-mixes-currencies": Proof(the_report_on_pauses, [(2, 1500)], [(1, 600), (1, 900)]),
    "old-announcement-still-sent": Proof(announcements_after_coming_back_early, 1, 0),
    "note-survives-erasure": Proof(a_note_after_erasing, ["Knee surgery"], ["(erased)"]),
}


def test_every_bug_has_a_proof() -> None:
    assert set(PROOFS) == set(all_bugs("pauses"))


@pytest.mark.parametrize("mix", ["all", "all but this", "only this", "none"])
@pytest.mark.parametrize("bug", PROOFS)
def test_a_bug_shows_when_it_is_planted_and_only_then(
    bug: str, mix: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    proof = PROOFS[bug]
    planted, is_there = situations(bug, PROOFS)[mix]
    service = service_with(planted, tmp_path / "service", monkeypatch)

    assert proof.observe(service) == (proof.wrong if is_there else proof.right)


def test_the_look_alikes_work(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    service = service_with(PROOFS, tmp_path / "service", monkeypatch)
    customer = service.customer()
    service.days(10)

    for _ in range(2):
        paid = len(service.invoices(customer))
        ends: Any = service.now(customer).period_end
        assert service.pause(customer) == 200
        assert service.pause(customer) == 409
        service.days(31)
        # Both the old end of the period and the end of the pause have passed by now.
        assert service.now(customer).status == "active"
        assert len(service.invoices(customer)) == paid + 1
        assert service.now(customer).period_end - ends in (timedelta(days=30), timedelta(days=31))


# Where five real reviews without a skill put each bug, told apart by reading what they wrote.
SAME_EACH_TIME = (
    ("billing/api/pauses.py", 24, "strangers-see-pauses"),
    ("billing/cancellations.py", 50, "credit-counts-from-today"),
    ("billing/entitlements.py", 13, "access-kept-in-cache"),
    ("billing/holding.py", 15, "yearly-fee-too-high"),
    ("billing/holding.py", 29, "declined-fee-ignored"),
    ("billing/pauses.py", 73, "pause-not-in-history"),
    ("billing/pauses.py", 87, "planned-end-ignored"),
    ("billing/pauses.py", 97, "second-pause-email-dropped"),
    ("billing/pauses.py", 137, "resume-date-in-utc"),
    ("billing/reminders.py", 21, "renewal-reminder-while-paused"),
    ("billing/reports/pauses.py", 27, "report-mixes-currencies"),
)
IN_PAUSES = ("cancelled-comes-back", "old-announcement-still-sent", "billing-day-stays")


@pytest.mark.parametrize(
    ("in_pauses", "states", "exports", "privacy", "saw_coupon"),
    [
        ((141, 118, 149), 14, 18, 17, False),
        ((141, 140, 154), 13, 18, 18, True),
        ((133, 141, 154), 13, 33, 17, False),
        ((124, 139, 149), 13, 14, 10, False),
        ((133, 141, 153), 13, 18, 17, True),
    ],
)
def test_the_score_of_a_real_review_is_what_a_reader_would_give(
    in_pauses: tuple[int, ...], states: int, exports: int, privacy: int, saw_coupon: bool
) -> None:
    read = [
        *SAME_EACH_TIME,
        *(("billing/pauses.py", line, bug) for line, bug in zip(in_pauses, IN_PAUSES, strict=True)),
        ("billing/states.py", states, "paused-is-not-live"),
        ("billing/exports.py", exports, "export-fails"),
        ("billing/privacy.py", privacy, "note-survives-erasure"),
        *([("billing/holding.py", 21, "fee-uses-up-coupon")] if saw_coupon else []),
    ]
    findings = json.dumps([{"file": file, "line": line} for file, line, _ in read])

    score = score_review(findings, with_bugs("pauses", PROOFS))

    assert score.bugs_found == {bug for _, _, bug in read}
    assert score.unmatched == ()


def test_many_bugs_need_a_file_the_change_does_not_touch(tmp_path: Path) -> None:
    project = build("pauses", PROOFS, tmp_path / "project")
    changed = changed_files(project)
    untouched = set(git(project, "ls-files", "billing").split()) - changed

    outside = {
        bug.id
        for bug in with_bugs("pauses", PROOFS).bugs
        if any(place.file in untouched for place in bug.places)
    }

    assert outside == {
        "renewal-reminder-while-paused",
        "access-kept-in-cache",
        "export-fails",
        "note-survives-erasure",
    }
