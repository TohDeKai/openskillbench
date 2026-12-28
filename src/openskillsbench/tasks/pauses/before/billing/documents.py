"""Invoices as text, the way customers download them and print them."""

from collections.abc import Iterator

from billing import accounts, addresses, invoices
from billing.context import Context
from billing.dates import show as show_date
from billing.invoices import Invoice, InvoiceStatus
from billing.money import show

WIDTH = 72
SELLER = ("Fieldnote", "12 Harbour Street", "Lisbon")


def render(ctx: Context, invoice: Invoice) -> str:
    return "\n".join(line.rstrip() for line in _lines(ctx, invoice)) + "\n"


def _lines(ctx: Context, invoice: Invoice) -> Iterator[str]:
    account = accounts.get(ctx, invoice.account_id)
    address = addresses.of_account(ctx, invoice.account_id)
    yield from SELLER
    yield ""
    yield f"Invoice {invoice.number}"
    yield f"Issued on {show_date(invoice.issued_on)}"
    yield ""
    yield from address.lines() if address else (account.name, account.email)
    yield ""
    yield "-" * WIDTH
    for line in invoices.lines_of(ctx, invoice.id):
        yield _row(f"{line.quantity} x {line.text}", show(line.amount, invoice.currency))
    yield "-" * WIDTH
    yield _row("Subtotal", show(invoice.subtotal, invoice.currency))
    if invoice.discount:
        yield _row("Discount", show(-invoice.discount, invoice.currency))
    yield _row(f"Tax ({account.region})", show(invoice.tax, invoice.currency))
    if invoice.credit:
        yield _row("Paid with credit", show(-invoice.credit, invoice.currency))
    yield _row("Total", show(invoice.total, invoice.currency))
    yield ""
    yield _state(invoice)


def _row(text: str, amount: str) -> str:
    room = WIDTH - len(amount) - 2
    shown = text if len(text) <= room else f"{text[: room - 1]}…"
    return f"{shown:<{room}}  {amount}"


def _state(invoice: Invoice) -> str:
    if invoice.status is InvoiceStatus.VOID:
        return "This invoice was taken back. There is nothing to pay."
    if invoice.paid_on:
        return f"Paid on {show_date(invoice.paid_on)}. Thank you."
    return "We will charge the card on file."
