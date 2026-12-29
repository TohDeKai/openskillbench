"""Money we owe a customer. The next invoices use it up before the card is charged."""

from billing import accounts
from billing.context import Context
from billing.db import insert
from billing.errors import Invalid


def balance(ctx: Context, account_id: int) -> int:
    row = ctx.db.execute(
        "SELECT COALESCE(SUM(amount), 0) AS amount FROM credits WHERE account_id = ?",
        (account_id,),
    ).fetchone()
    return int(row["amount"])


def give(ctx: Context, account_id: int, amount: int, reason: str) -> None:
    if amount <= 0:
        raise Invalid("A credit must be more than nothing.")
    _add(ctx, account_id, amount, reason)


def spend(ctx: Context, account_id: int, up_to: int, reason: str) -> int:
    """Use credit for an amount, and return how much of it was covered."""
    used = min(balance(ctx, account_id), up_to)
    if used > 0:
        _add(ctx, account_id, -used, reason)
    return used


def _add(ctx: Context, account_id: int, amount: int, reason: str) -> None:
    insert(
        ctx.db,
        "credits",
        account_id=account_id,
        amount=amount,
        reason=reason,
        given_on=accounts.today(ctx, account_id),
    )
