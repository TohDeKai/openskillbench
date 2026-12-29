"""Requests from customers to see, or to erase, what we know about them."""

from typing import Any

from billing import accounts, audit
from billing.context import Context
from billing.errors import Conflict

# Where names, addresses and words that people typed are kept. All have an `account_id`.
PERSONAL = {
    "addresses": ("company", "street", "postcode", "city", "tax_number"),
    "api_keys": ("name",),
    "audit": ("actor", "detail"),
    "comments": ("text",),
    "endpoints": ("url",),
    "members": ("email",),
    "notices": ("subject", "body"),
    "pauses": ("note",),
}
ERASED = "(erased)"


def collect(ctx: Context, account_id: int) -> dict[str, Any]:
    """Everything personal, for a customer who asks what we have."""
    account = accounts.get(ctx, account_id)
    found: dict[str, Any] = {"accounts": [{"name": account.name, "email": account.email}]}
    for table, columns in PERSONAL.items():
        rows = ctx.db.execute(
            f"SELECT {', '.join(columns)} FROM {table} WHERE account_id = ? ORDER BY id",
            (account_id,),
        )
        found[table] = [dict(row) for row in rows]
    return found


def erase(ctx: Context, account_id: int, actor: str) -> None:
    """Remove what is personal and keep what the tax office wants to see."""
    account = accounts.get(ctx, account_id)
    if not account.closed_on:
        raise Conflict("Close the account before erasing it.")
    ctx.db.execute("DELETE FROM notices WHERE account_id = ? AND sent_at IS NULL", (account_id,))
    ctx.db.execute(
        "UPDATE accounts SET name = ?, email = ? WHERE id = ?", (ERASED, ERASED, account_id)
    )
    # Two members of one account cannot have the same address, erased or not.
    ctx.db.execute("UPDATE members SET email = ? || id WHERE account_id = ?", (ERASED, account_id))
    for table, columns in PERSONAL.items():
        if table != "members":
            settings = ", ".join(f"{column} = ?" for column in columns)
            ctx.db.execute(
                f"UPDATE {table} SET {settings} WHERE account_id = ?",
                (*(ERASED for _ in columns), account_id),
            )
    audit.write(ctx, actor, "account.erased", account_id)
