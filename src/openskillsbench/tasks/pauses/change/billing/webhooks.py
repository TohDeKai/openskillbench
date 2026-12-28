"""Tells a customer's own systems what happened to their account."""

import hashlib
import hmac
import json
import secrets
from datetime import timedelta
from urllib.parse import urlsplit

from billing.context import Context
from billing.db import insert, update
from billing.errors import Invalid, NotFound
from billing.events import Event, listen

SENT_OUT = frozenset(
    {
        "payment.failed",
        "payment.recovered",
        "subscription.cancelled",
        "subscription.changed",
        "subscription.paused",
        "subscription.renewed",
        "subscription.resumed",
        "subscription.started",
    }
)
# Minutes to wait after the first failure, the second, and so on.
WAITS = (5, 30, 120, 720)


def add_endpoint(ctx: Context, account_id: int, url: str) -> tuple[int, str]:
    """Register an address. The secret is shown once, and signs every message."""
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        raise Invalid("The address must start with https://.")
    secret = secrets.token_hex(24)
    endpoint_id = insert(ctx.db, "endpoints", account_id=account_id, url=url, secret=secret)
    return endpoint_id, secret


def remove_endpoint(ctx: Context, account_id: int, endpoint_id: int) -> None:
    done = ctx.db.execute(
        "DELETE FROM endpoints WHERE id = ? AND account_id = ?", (endpoint_id, account_id)
    )
    if not done.rowcount:
        raise NotFound(f"There is no address {endpoint_id} in this account.")


@listen
def schedule(ctx: Context, event: Event) -> None:
    if event.name not in SENT_OUT:
        return
    for row in ctx.db.execute(
        "SELECT id FROM endpoints WHERE account_id = ?", (event.account_id,)
    ).fetchall():
        insert(
            ctx.db,
            "deliveries",
            event_id=event.id,
            endpoint_id=row["id"],
            next_at=ctx.clock.now(),
        )


def deliver_due(ctx: Context) -> int:
    now = ctx.clock.now()
    rows = ctx.db.execute(
        "SELECT d.id, d.failures, p.url, p.secret, e.name, e.data, e.happened_at "
        "FROM deliveries d JOIN endpoints p ON p.id = d.endpoint_id "
        "JOIN events e ON e.id = d.event_id "
        "WHERE d.done_at IS NULL AND d.next_at <= ? ORDER BY d.id",
        (now.isoformat(),),
    ).fetchall()
    delivered = 0
    for row in rows:
        body = json.dumps(
            {
                "event": row["name"],
                "happened_at": row["happened_at"],
                "data": json.loads(row["data"]),
            }
        )
        status = ctx.http.post(row["url"], body, {"Fieldnote-Signature": sign(row["secret"], body)})
        if 200 <= status < 300:
            update(ctx.db, "deliveries", row["id"], done_at=now)
            delivered += 1
        elif row["failures"] < len(WAITS):
            wait = timedelta(minutes=WAITS[row["failures"]])
            update(
                ctx.db,
                "deliveries",
                row["id"],
                failures=row["failures"] + 1,
                next_at=now + wait,
            )
        else:
            ctx.db.execute("DELETE FROM deliveries WHERE id = ?", (row["id"],))
    return delivered


def sign(secret: str, body: str) -> str:
    return hmac.new(secret.encode(), body.encode(), hashlib.sha256).hexdigest()
