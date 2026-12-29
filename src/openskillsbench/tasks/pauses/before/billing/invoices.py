import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from billing import accounts, credits, dates, tax
from billing.context import Context
from billing.db import insert, update
from billing.errors import Conflict, NotFound
from billing.money import portion


class InvoiceStatus(StrEnum):
    OPEN = "open"
    PAID = "paid"
    VOID = "void"


@dataclass(frozen=True)
class Line:
    text: str
    quantity: int
    unit_amount: int

    @property
    def amount(self) -> int:
        return self.quantity * self.unit_amount


@dataclass(frozen=True)
class Invoice:
    id: int
    account_id: int
    subscription_id: int | None
    status: InvoiceStatus
    currency: str
    subtotal: int
    discount: int
    tax: int
    credit: int
    total: int
    issued_on: date
    paid_on: date | None

    @property
    def number(self) -> str:
        return f"F-{self.id + 10_000}"


def _read(row: sqlite3.Row) -> Invoice:
    return Invoice(
        id=row["id"],
        account_id=row["account_id"],
        subscription_id=row["subscription_id"],
        status=InvoiceStatus(row["status"]),
        currency=row["currency"],
        subtotal=row["subtotal"],
        discount=row["discount"],
        tax=row["tax"],
        credit=row["credit"],
        total=row["total"],
        issued_on=date.fromisoformat(row["issued_on"]),
        paid_on=dates.parse(row["paid_on"]),
    )


def create(
    ctx: Context,
    account_id: int,
    subscription_id: int | None,
    lines: Sequence[Line],
    discount: int = 0,
) -> Invoice:
    """Issue an invoice. `discount` is in basis points. Credit is used up here."""
    account = accounts.get(ctx, account_id)
    subtotal = sum(line.amount for line in lines)
    taken_off = portion(subtotal, discount)
    taxed = tax.on(subtotal - taken_off, account.region)
    due = subtotal - taken_off + taxed
    credit = credits.spend(ctx, account_id, due, "Used for an invoice")
    invoice_id = insert(
        ctx.db,
        "invoices",
        account_id=account_id,
        subscription_id=subscription_id,
        status=InvoiceStatus.OPEN,
        currency=account.currency,
        subtotal=subtotal,
        discount=taken_off,
        tax=taxed,
        credit=credit,
        total=due - credit,
        issued_on=ctx.clock.today(account.zone),
    )
    for line in lines:
        insert(
            ctx.db,
            "invoice_lines",
            invoice_id=invoice_id,
            text=line.text,
            quantity=line.quantity,
            unit_amount=line.unit_amount,
        )
    return get(ctx, invoice_id)


def get(ctx: Context, invoice_id: int) -> Invoice:
    row = ctx.db.execute("SELECT * FROM invoices WHERE id = ?", (invoice_id,)).fetchone()
    if row is None:
        raise NotFound(f"There is no invoice {invoice_id}.")
    return _read(row)


def lines_of(ctx: Context, invoice_id: int) -> list[Line]:
    rows = ctx.db.execute(
        "SELECT * FROM invoice_lines WHERE invoice_id = ? ORDER BY id", (invoice_id,)
    )
    return [Line(row["text"], row["quantity"], row["unit_amount"]) for row in rows]


def of_account(ctx: Context, account_id: int) -> list[Invoice]:
    rows = ctx.db.execute(
        "SELECT * FROM invoices WHERE account_id = ? ORDER BY id DESC", (account_id,)
    )
    return [_read(row) for row in rows]


def unpaid(ctx: Context, subscription_id: int) -> list[Invoice]:
    rows = ctx.db.execute(
        "SELECT * FROM invoices WHERE subscription_id = ? AND status = ? ORDER BY id",
        (subscription_id, InvoiceStatus.OPEN),
    )
    return [_read(row) for row in rows]


def mark_paid(ctx: Context, invoice: Invoice) -> None:
    today = accounts.today(ctx, invoice.account_id)
    update(ctx.db, "invoices", invoice.id, status=InvoiceStatus.PAID, paid_on=today)


def void(ctx: Context, invoice: Invoice) -> None:
    """Take an invoice back. Credit that it used goes back to the customer."""
    if invoice.status is not InvoiceStatus.OPEN:
        raise Conflict(f"Invoice {invoice.number} is {invoice.status}, so it stays.")
    update(ctx.db, "invoices", invoice.id, status=InvoiceStatus.VOID)
    if invoice.credit:
        credits.give(ctx, invoice.account_id, invoice.credit, f"Returned from {invoice.number}")
