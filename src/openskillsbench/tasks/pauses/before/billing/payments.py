from billing import accounts, invoices
from billing.context import Context
from billing.db import insert
from billing.invoices import Invoice
from billing.outside import Charge


def collect(ctx: Context, invoice: Invoice) -> bool:
    """Charge the customer's card for an invoice, and say whether that worked."""
    if invoice.total == 0:
        invoices.mark_paid(ctx, invoice)
        return True
    card = accounts.get(ctx, invoice.account_id).card
    if card:
        charge = ctx.gateway.charge(card, invoice.total, invoice.currency, invoice.number)
    else:
        charge = Charge(False, message="There is no card on file.")
    insert(
        ctx.db,
        "payment_attempts",
        invoice_id=invoice.id,
        tried_at=ctx.clock.now(),
        succeeded=charge.succeeded,
        message=charge.message,
        receipt=charge.receipt,
    )
    if charge.succeeded:
        invoices.mark_paid(ctx, invoice)
    return charge.succeeded


def last_problem(ctx: Context, invoice_id: int) -> str:
    row = ctx.db.execute(
        "SELECT message FROM payment_attempts WHERE invoice_id = ? AND NOT succeeded "
        "ORDER BY id DESC LIMIT 1",
        (invoice_id,),
    ).fetchone()
    return row["message"] if row else ""
