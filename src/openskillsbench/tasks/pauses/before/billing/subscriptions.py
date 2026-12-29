"""Subscriptions as they are stored. What can happen to one is in the modules around this."""

import sqlite3
from dataclasses import dataclass
from datetime import date

from billing import accounts, dates, history
from billing.context import Context
from billing.db import marks, update
from billing.errors import NotFound
from billing.states import LIVE, Status


@dataclass(frozen=True)
class Subscription:
    id: int
    account_id: int
    plan: str
    seats: int
    # Fewer seats, from the next renewal on.
    next_seats: int | None
    status: Status
    # The days that were paid for: from the start up to, but not on, the end.
    period_start: date
    period_end: date
    billing_day: int
    discount: int
    cancel_on: date | None


def _read(row: sqlite3.Row) -> Subscription:
    return Subscription(
        id=row["id"],
        account_id=row["account_id"],
        plan=row["plan"],
        seats=row["seats"],
        next_seats=row["next_seats"],
        status=Status(row["status"]),
        period_start=date.fromisoformat(row["period_start"]),
        period_end=date.fromisoformat(row["period_end"]),
        billing_day=row["billing_day"],
        discount=row["discount"],
        cancel_on=dates.parse(row["cancel_on"]),
    )


def get(ctx: Context, subscription_id: int) -> Subscription:
    row = ctx.db.execute("SELECT * FROM subscriptions WHERE id = ?", (subscription_id,)).fetchone()
    if row is None:
        raise NotFound(f"There is no subscription {subscription_id}.")
    return _read(row)


def of_account(ctx: Context, account_id: int) -> list[Subscription]:
    rows = ctx.db.execute(
        "SELECT * FROM subscriptions WHERE account_id = ? ORDER BY id DESC", (account_id,)
    )
    return [_read(row) for row in rows]


def current(ctx: Context, account_id: int) -> Subscription | None:
    """The one subscription that an account has now, if it has one."""
    return next((it for it in of_account(ctx, account_id) if it.status in LIVE), None)


def everything(ctx: Context) -> list[Subscription]:
    return [_read(row) for row in ctx.db.execute("SELECT * FROM subscriptions ORDER BY id")]


def due(ctx: Context, column: str, *statuses: Status) -> list[Subscription]:
    """Subscriptions in one of these statuses for which the date in a column has come."""
    rows = ctx.db.execute(
        f"SELECT * FROM subscriptions WHERE {column} <= ? AND status IN ({marks(statuses)}) "
        "ORDER BY id",
        (ctx.clock.latest_today().isoformat(), *statuses),
    ).fetchall()
    return [
        found
        for found in map(_read, rows)
        if getattr(found, column) <= accounts.today(ctx, found.account_id)
    ]


def set_status(ctx: Context, subscription: Subscription, status: Status) -> Subscription:
    update(ctx.db, "subscriptions", subscription.id, status=status)
    history.record(ctx, subscription.id, status, accounts.today(ctx, subscription.account_id))
    return get(ctx, subscription.id)
