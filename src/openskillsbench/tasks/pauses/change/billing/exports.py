"""Files for the finance team, who open them in a spreadsheet."""

import csv
import io
from collections.abc import Iterable, Sequence
from datetime import date

from billing import accounts, dates, invoices, plans, subscriptions
from billing.context import Context
from billing.invoices import InvoiceStatus
from billing.money import plain
from billing.states import Status

_STATUS_NAMES = {
    Status.TRIAL: "Free trial",
    Status.ACTIVE: "Paying",
    Status.PAST_DUE: "Payment late",
    Status.PAUSED: "Paused",
    Status.CANCELLED: "Ended",
}


def subscriptions_file(ctx: Context) -> str:
    rows = []
    for subscription in subscriptions.everything(ctx):
        account = accounts.get(ctx, subscription.account_id)
        plan = plans.get(subscription.plan)
        rows.append(
            (
                account.id,
                _safe(account.name),
                plan.name,
                subscription.seats,
                _STATUS_NAMES[subscription.status],
                account.currency,
                plain(plans.monthly(plan, account.currency) * subscription.seats, account.currency),
                subscription.period_end.isoformat(),
            )
        )
    head = ("Account", "Name", "Plan", "Seats", "Status", "Currency", "Monthly", "Period ends")
    return _file(head, rows)


def invoices_file(ctx: Context, month: date) -> str:
    first, after = dates.month_of(month)
    rows = []
    for row in ctx.db.execute(
        "SELECT id FROM invoices WHERE issued_on >= ? AND issued_on < ? AND status != ? "
        "ORDER BY id",
        (first.isoformat(), after.isoformat(), InvoiceStatus.VOID),
    ).fetchall():
        invoice = invoices.get(ctx, row["id"])
        amounts = (
            invoice.subtotal,
            invoice.discount,
            invoice.tax,
            invoice.credit,
            invoice.total,
        )
        rows.append(
            (
                invoice.number,
                invoice.account_id,
                invoice.issued_on.isoformat(),
                invoice.paid_on.isoformat() if invoice.paid_on else "",
                invoice.currency,
                *(plain(amount, invoice.currency) for amount in amounts),
            )
        )
    head = ("Number", "Account", "Issued", "Paid", "Currency")
    return _file((*head, "Subtotal", "Discount", "Tax", "Credit", "Total"), rows)


def _file(head: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(head)
    writer.writerows(rows)
    return out.getvalue()


def _safe(text: str) -> str:
    """Keep a spreadsheet from reading a customer's name as a formula."""
    return f"'{text}" if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text
