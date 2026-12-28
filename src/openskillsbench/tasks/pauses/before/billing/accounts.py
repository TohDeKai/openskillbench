import sqlite3
from dataclasses import dataclass
from datetime import date
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from billing import audit, dates, tax
from billing.context import Context
from billing.db import insert, marks, update
from billing.errors import Conflict, Invalid, NotFound
from billing.money import DECIMALS
from billing.states import LIVE


@dataclass(frozen=True)
class Account:
    id: int
    name: str
    email: str
    currency: str
    zone: str
    region: str
    card: str
    opened_on: date
    closed_on: date | None


def _read(row: sqlite3.Row) -> Account:
    return Account(
        id=row["id"],
        name=row["name"],
        email=row["email"],
        currency=row["currency"],
        zone=row["zone"],
        region=row["region"],
        card=row["card"],
        opened_on=date.fromisoformat(row["opened_on"]),
        closed_on=dates.parse(row["closed_on"]),
    )


def open_account(
    ctx: Context, name: str, email: str, currency: str, zone: str, region: str
) -> Account:
    if currency not in DECIMALS:
        raise Invalid(f"We do not sell in {currency!r}.")
    try:
        ZoneInfo(zone)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise Invalid(f"There is no time zone called {zone!r}.") from error
    account_id = insert(
        ctx.db,
        "accounts",
        name=name,
        email=check_email(email),
        currency=currency,
        zone=zone,
        region=tax.check_region(region),
        opened_on=ctx.clock.today(zone),
    )
    return get(ctx, account_id)


def check_email(email: str) -> str:
    name, at, host = email.strip().partition("@")
    if not (name and at and "." in host) or " " in email.strip():
        raise Invalid(f"{email!r} is not an email address.")
    return email.strip().lower()


def get(ctx: Context, account_id: int) -> Account:
    row = ctx.db.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
    if row is None:
        raise NotFound(f"There is no account {account_id}.")
    return _read(row)


def search(ctx: Context, text: str, limit: int = 20) -> list[Account]:
    like = "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    rows = ctx.db.execute(
        "SELECT * FROM accounts WHERE name LIKE ? ESCAPE '\\' OR email LIKE ? ESCAPE '\\' "
        "ORDER BY name, id LIMIT ?",
        (like, like, limit),
    )
    return [_read(row) for row in rows]


def today(ctx: Context, account_id: int) -> date:
    """The date where the customer is."""
    return ctx.clock.today(get(ctx, account_id).zone)


def change_contact(ctx: Context, account_id: int, name: str, email: str, actor: str) -> Account:
    update(ctx.db, "accounts", account_id, name=name, email=check_email(email))
    audit.write(ctx, actor, "account.contact_changed", account_id)
    return get(ctx, account_id)


def change_card(ctx: Context, account_id: int, card: str, actor: str) -> Account:
    """`card` is the payment provider's token. We never see the number."""
    update(ctx.db, "accounts", account_id, card=card)
    audit.write(ctx, actor, "account.card_changed", account_id)
    return get(ctx, account_id)


def close(ctx: Context, account_id: int, actor: str) -> Account:
    account = get(ctx, account_id)
    if account.closed_on:
        raise Conflict("This account is closed already.")
    live = ctx.db.execute(
        f"SELECT 1 FROM subscriptions WHERE account_id = ? AND status IN ({marks(LIVE)})",
        (account_id, *LIVE),
    ).fetchone()
    if live:
        raise Conflict("Cancel the subscription before closing the account.")
    update(ctx.db, "accounts", account_id, closed_on=ctx.clock.today(account.zone), card="")
    audit.write(ctx, actor, "account.closed", account_id)
    return get(ctx, account_id)
