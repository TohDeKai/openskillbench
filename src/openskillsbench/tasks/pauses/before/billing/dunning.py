"""What happens after a renewal could not be charged: try again, and stop in the end."""

from datetime import timedelta

from billing import (
    accounts,
    cancellations,
    events,
    invoices,
    notices,
    payments,
    subscriptions,
)
from billing.context import Context
from billing.dates import show
from billing.db import insert, update
from billing.invoices import Invoice, InvoiceStatus
from billing.money import show as show_amount
from billing.states import Status
from billing.subscriptions import Subscription
from billing.work import each

# Days to wait after the first failure, the second, and so on.
WAITS = (3, 4, 5)


def begin(ctx: Context, subscription: Subscription, invoice: Invoice) -> None:
    subscriptions.set_status(ctx, subscription, Status.PAST_DUE)
    next_on = accounts.today(ctx, subscription.account_id) + timedelta(days=WAITS[0])
    insert(ctx.db, "retries", invoice_id=invoice.id, failures=1, next_on=next_on)
    _tell(ctx, invoice, 1, show(next_on))
    events.publish(ctx, "payment.failed", subscription.account_id, invoice=invoice.number)


def _tell(ctx: Context, invoice: Invoice, failures: int, next_on: str) -> None:
    notices.queue(
        ctx,
        invoice.account_id,
        "payment_failed",
        f"failed-{invoice.id}-{failures}",
        invoice.subscription_id,
        number=invoice.number,
        amount=show_amount(invoice.total, invoice.currency),
        problem=payments.last_problem(ctx, invoice.id),
        next_on=next_on,
    )


def retry_due(ctx: Context) -> int:
    rows = ctx.db.execute(
        "SELECT invoice_id FROM retries WHERE next_on <= ? ORDER BY id",
        (ctx.clock.latest_today().isoformat(),),
    ).fetchall()
    due = [invoices.get(ctx, row["invoice_id"]) for row in rows]
    return each(ctx, due, _retry)


def _retry(ctx: Context, invoice: Invoice) -> None:
    row = ctx.db.execute("SELECT * FROM retries WHERE invoice_id = ?", (invoice.id,)).fetchone()
    today = accounts.today(ctx, invoice.account_id)
    if row["next_on"] > today.isoformat():
        return
    if invoice.status is not InvoiceStatus.OPEN:
        _forget(ctx, invoice)
        return
    if payments.collect(ctx, invoice):
        recover(ctx, invoice)
        return
    failures = row["failures"] + 1
    if failures > len(WAITS):
        _give_up(ctx, invoice)
        return
    next_on = today + timedelta(days=WAITS[failures - 1])
    update(ctx.db, "retries", row["id"], failures=failures, next_on=next_on)
    _tell(ctx, invoice, failures, show(next_on))


def recover(ctx: Context, invoice: Invoice) -> None:
    """Put a subscription back to normal after its invoice was paid."""
    _forget(ctx, invoice)
    assert invoice.subscription_id is not None
    subscription = subscriptions.get(ctx, invoice.subscription_id)
    if subscription.status is Status.PAST_DUE:
        subscriptions.set_status(ctx, subscription, Status.ACTIVE)
    notices.queue(
        ctx,
        invoice.account_id,
        "payment_recovered",
        f"recovered-{invoice.id}",
        subscription.id,
        number=invoice.number,
    )
    events.publish(ctx, "payment.recovered", invoice.account_id, invoice=invoice.number)


def _give_up(ctx: Context, invoice: Invoice) -> None:
    _forget(ctx, invoice)
    invoices.void(ctx, invoice)
    assert invoice.subscription_id is not None
    notices.queue(
        ctx,
        invoice.account_id,
        "cancelled_unpaid",
        f"unpaid-{invoice.id}",
        invoice.subscription_id,
        number=invoice.number,
    )
    cancellations.end(ctx, subscriptions.get(ctx, invoice.subscription_id), "schedule")


def _forget(ctx: Context, invoice: Invoice) -> None:
    ctx.db.execute("DELETE FROM retries WHERE invoice_id = ?", (invoice.id,))
