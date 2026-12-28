"""Keys that let a customer's own programs talk to us. Only some plans include that."""

import hashlib
import secrets
import sqlite3
from dataclasses import dataclass

from billing import accounts, audit, entitlements
from billing.context import Context
from billing.db import insert, update
from billing.errors import Forbidden, Invalid, NotFound

FEATURE = "api"
MOST_KEYS = 10
PREFIX = "fn_"


@dataclass(frozen=True)
class Key:
    id: int
    account_id: int
    name: str
    ending: str
    is_revoked: bool


def _read(row: sqlite3.Row) -> Key:
    return Key(
        id=row["id"],
        account_id=row["account_id"],
        name=row["name"],
        ending=row["ending"],
        is_revoked=row["revoked_at"] is not None,
    )


def create(ctx: Context, account_id: int, name: str, actor: str) -> tuple[Key, str]:
    """Make a key. This is the only time that it can be read: we keep a digest."""
    if FEATURE not in entitlements.features(ctx, accounts.get(ctx, account_id).id):
        raise Forbidden("The plan of this account does not include the API.")
    if len([key for key in of_account(ctx, account_id) if not key.is_revoked]) >= MOST_KEYS:
        raise Invalid(f"An account has at most {MOST_KEYS} keys. Revoke one first.")
    secret = PREFIX + secrets.token_urlsafe(32)
    key_id = insert(
        ctx.db,
        "api_keys",
        account_id=account_id,
        name=name,
        ending=secret[-4:],
        digest=_digest(secret),
        created_at=ctx.clock.now(),
    )
    audit.write(ctx, actor, "key.created", account_id, name)
    return next(key for key in of_account(ctx, account_id) if key.id == key_id), secret


def of_account(ctx: Context, account_id: int) -> list[Key]:
    rows = ctx.db.execute("SELECT * FROM api_keys WHERE account_id = ? ORDER BY id", (account_id,))
    return [_read(row) for row in rows]


def revoke(ctx: Context, account_id: int, key_id: int, actor: str) -> None:
    found = [key for key in of_account(ctx, account_id) if key.id == key_id]
    if not found:
        raise NotFound(f"There is no key {key_id} in this account.")
    if not found[0].is_revoked:
        update(ctx.db, "api_keys", key_id, revoked_at=ctx.clock.now())
        audit.write(ctx, actor, "key.revoked", account_id, found[0].name)


def account_for(ctx: Context, secret: str) -> int:
    """The account that a key belongs to, if the key can be used right now."""
    row = ctx.db.execute(
        "SELECT * FROM api_keys WHERE digest = ? AND revoked_at IS NULL", (_digest(secret),)
    ).fetchone()
    if row is None:
        raise Forbidden("This key is not valid.")
    if FEATURE not in entitlements.features(ctx, row["account_id"]):
        raise Forbidden("The plan of this account does not include the API.")
    return int(row["account_id"])


def _digest(secret: str) -> str:
    # The secret is long and random, so a plain digest is enough.
    return hashlib.sha256(secret.encode()).hexdigest()
