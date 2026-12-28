"""Pausing a subscription for some months, and starting it again."""

import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta

from billing import accounts, audit, dates, events, holding, notices, plans, subscriptions
from billing.context import Context
from billing.db import insert, update
from billing.errors import Conflict, Invalid
from billing.states import Status
from billing.subscriptions import Subscription
from billing.work import each

MOST_MONTHS = 3
LONGEST_NOTE = 500
WARNING = timedelta(days=7)


@dataclass(frozen=True)
class Pause:
    id: int
    subscription_id: int
    months: int
    note: str
    paused_on: date
    resume_on: date
    resumed_on: date | None


def _read(row: sqlite3.Row) -> Pause:
    return Pause(
        id=row["id"],
        subscription_id=row["subscription_id"],
        months=row["months"],
        note=row["note"],
        paused_on=date.fromisoformat(row["paused_on"]),
        resume_on=date.fromisoformat(row["resume_on"]),
        resumed_on=dates.parse(row["resumed_on"]),
    )


def of_subscription(ctx: Context, subscription_id: int) -> list[Pause]:
    rows = ctx.db.execute(
        "SELECT * FROM pauses WHERE subscription_id = ? ORDER BY id DESC", (subscription_id,)
    )
    return [_read(row) for row in rows]


def latest(ctx: Context, subscription_id: int) -> Pause:
    return of_subscription(ctx, subscription_id)[0]


def pause(
    ctx: Context, subscription: Subscription, months: int, note: str, actor: str
) -> Subscription:
    """Stop a subscription today. It starts again by itself after some months."""
    _check(subscription, months, note)
    today = accounts.today(ctx, subscription.account_id)
    resume_on = dates.add_months(today, months)
    invoice = holding.charge(ctx, subscription, months)
    pause_id = insert(
        ctx.db,
        "pauses",
        account_id=subscription.account_id,
        subscription_id=subscription.id,
        invoice_id=invoice.id,
        months=months,
        note=note,
        paused_on=today,
        resume_on=resume_on,
    )
    paused = subscriptions.set_status(ctx, subscription, Status.PAUSED)
    notices.drop(ctx, subscription.id, "renewal_soon")
    _tell(ctx, paused, pause_id, resume_on)
    audit.write(ctx, actor, "subscription.paused", subscription.account_id, f"until {resume_on}")
    events.publish(ctx, "subscription.paused", subscription.account_id, until=resume_on.isoformat())
    return paused


def _check(subscription: Subscription, months: int, note: str) -> None:
    if not 1 <= months <= MOST_MONTHS:
        raise Invalid(f"A pause lasts 1 to {MOST_MONTHS} months.")
    if len(note) > LONGEST_NOTE:
        raise Invalid(f"A note has at most {LONGEST_NOTE} characters.")
    if subscription.status is not Status.ACTIVE:
        raise Conflict("Only a running subscription that is paid for can be paused.")
    if subscription.cancel_on:
        raise Conflict("This subscription is about to end. Keep it before pausing it.")


def _tell(ctx: Context, subscription: Subscription, pause_id: int, resume_on: date) -> None:
    plan = plans.get(subscription.plan).name
    notices.queue(
        ctx,
        subscription.account_id,
        "paused",
        f"paused-{pause_id}",
        subscription.id,
        plan=plan,
        resume_on=dates.show(resume_on),
    )
    notices.queue(
        ctx,
        subscription.account_id,
        "pause_ending",
        f"pause-ending-{pause_id}",
        subscription.id,
        send_on=resume_on - WARNING,
        plan=plan,
        resume_on=dates.show(resume_on),
    )


def resume(ctx: Context, subscription: Subscription, actor: str) -> Subscription:
    """Start a paused subscription again before its time."""
    if subscription.status is not Status.PAUSED:
        raise Conflict("This subscription is not paused.")
    return _start_again(ctx, subscription, actor)


def resume_due(ctx: Context) -> int:
    """Start every subscription again whose pause is over."""
    rows = ctx.db.execute(
        "SELECT p.subscription_id, p.account_id, p.resume_on FROM pauses p "
        "JOIN subscriptions s ON s.id = p.subscription_id "
        "WHERE p.resumed_on IS NULL AND s.status = ? AND p.resume_on <= ? ORDER BY p.id",
        (Status.PAUSED, ctx.clock.latest_today().isoformat()),
    ).fetchall()
    due = [
        subscriptions.get(ctx, row["subscription_id"])
        for row in rows
        if date.fromisoformat(row["resume_on"]) <= accounts.today(ctx, row["account_id"])
    ]
    return each(ctx, due, lambda _, subscription: _start_again(ctx, subscription, "schedule"))


def _start_again(ctx: Context, subscription: Subscription, actor: str) -> Subscription:
    today = accounts.today(ctx, subscription.account_id)
    pause = latest(ctx, subscription.id)
    _move_period(ctx, subscription, today - pause.paused_on)
    update(ctx.db, "pauses", pause.id, resumed_on=today)
    notices.drop(ctx, subscription.id, "pause_ending")
    resumed = subscriptions.set_status(ctx, subscription, Status.ACTIVE)
    audit.write(ctx, actor, "subscription.resumed", subscription.account_id)
    events.publish(ctx, "subscription.resumed", subscription.account_id, plan=resumed.plan)
    return resumed


def _move_period(ctx: Context, subscription: Subscription, away: timedelta) -> None:
    """Give back the days that the customer had left when they paused."""
    period_end = subscription.period_end + away
    update(
        ctx.db,
        "subscriptions",
        subscription.id,
        period_start=subscription.period_start + away,
        period_end=period_end,
        billing_day=period_end.day,
    )
