"""Emails to customers. They are written to a queue first, and a job sends them."""

import sqlite3
from datetime import date

from billing import accounts
from billing.context import Context
from billing.db import marks, update
from billing.work import each

TEMPLATES = {
    "welcome": (
        "Welcome to Fieldnote",
        "Your {plan} subscription has started. It renews on {renews_on}.",
    ),
    "trial_started": (
        "Your free trial of Fieldnote",
        "Try {plan} for free until {ends_on}.",
    ),
    "trial_ending": (
        "Your free trial ends soon",
        "Your trial ends on {ends_on}. Add a card before then to keep your maps.",
    ),
    "trial_ended": (
        "Your free trial has ended",
        "We found no card to charge, so your subscription has stopped. Your maps are safe.",
    ),
    "renewal_soon": (
        "Your subscription renews soon",
        "Your {plan} subscription renews on {renews_on}. We will charge the card on file.",
    ),
    "paused": (
        "Your subscription is paused",
        "Your {plan} subscription starts again on {resume_on}. Until then your maps are safe.",
    ),
    "pause_ending": (
        "Your subscription starts again soon",
        "Your {plan} subscription starts again on {resume_on}.",
    ),
    "payment_failed": (
        "We could not charge your card",
        "Invoice {number} for {amount} is not paid: {problem} We will try again on {next_on}.",
    ),
    "payment_recovered": (
        "Thank you, your payment went through",
        "Invoice {number} is paid. There is nothing more to do.",
    ),
    "cancelled_unpaid": (
        "Your subscription has ended",
        "We could not collect invoice {number}, so your subscription has ended.",
    ),
    "cancelled": (
        "Your subscription has ended",
        "Your {plan} subscription ended on {ended_on}. Thank you for using Fieldnote.",
    ),
    "seat_given": (
        "You can use Fieldnote now",
        "{account} has given you a seat.",
    ),
}


def queue(
    ctx: Context,
    account_id: int,
    template: str,
    reference: str,
    subscription_id: int | None = None,
    send_on: date | None = None,
    **values: object,
) -> None:
    """Put an email in the queue. `reference` keeps the same one from going out twice."""
    subject, body = TEMPLATES[template]
    ctx.db.execute(
        "INSERT OR IGNORE INTO notices "
        "(account_id, subscription_id, template, reference, subject, body, send_on) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            account_id,
            subscription_id,
            template,
            reference,
            subject,
            body.format(**values),
            (send_on or accounts.today(ctx, account_id)).isoformat(),
        ),
    )


def drop(ctx: Context, subscription_id: int, *templates: str) -> None:
    """Take emails that have not gone out yet back out of the queue."""
    ctx.db.execute(
        "DELETE FROM notices WHERE sent_at IS NULL AND subscription_id = ? "
        f"AND template IN ({marks(templates)})",
        (subscription_id, *templates),
    )


def send_due(ctx: Context) -> int:
    rows = ctx.db.execute(
        "SELECT * FROM notices WHERE sent_at IS NULL AND send_on <= ? ORDER BY id",
        (ctx.clock.latest_today().isoformat(),),
    ).fetchall()
    due = [
        row
        for row in rows
        if date.fromisoformat(row["send_on"]) <= accounts.today(ctx, row["account_id"])
    ]
    return each(ctx, due, _send)


def _send(ctx: Context, row: sqlite3.Row) -> None:
    to = accounts.get(ctx, row["account_id"]).email
    ctx.mailer.send(to, row["subject"], row["body"])
    update(ctx.db, "notices", row["id"], sent_at=ctx.clock.now())
