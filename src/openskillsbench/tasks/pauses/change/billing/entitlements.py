"""What an account may use. The app asks on almost every request, so the answer is kept."""

import json

from billing import plans
from billing.context import Context
from billing.db import marks
from billing.events import Event, listen
from billing.states import Status

_WITH_ACCESS = (Status.TRIAL, Status.ACTIVE, Status.PAST_DUE)
_CHANGES_ACCESS = frozenset(
    {
        "subscription.started",
        "subscription.changed",
        "subscription.cancelled",
        "subscription.paused",
        "subscription.resumed",
    }
)


def features(ctx: Context, account_id: int) -> tuple[str, ...]:
    kept = ctx.db.execute(
        "SELECT features FROM feature_cache WHERE account_id = ?", (account_id,)
    ).fetchone()
    if kept:
        return tuple(json.loads(kept["features"]))
    found = _look_up(ctx, account_id)
    ctx.db.execute(
        "INSERT INTO feature_cache (account_id, features) VALUES (?, ?)",
        (account_id, json.dumps(found)),
    )
    return found


def _look_up(ctx: Context, account_id: int) -> tuple[str, ...]:
    row = ctx.db.execute(
        "SELECT plan FROM subscriptions "
        f"WHERE account_id = ? AND status IN ({marks(_WITH_ACCESS)})",
        (account_id, *_WITH_ACCESS),
    ).fetchone()
    return plans.get(row["plan"]).features if row else ()


@listen
def forget(ctx: Context, event: Event) -> None:
    if event.name in _CHANGES_ACCESS:
        ctx.db.execute("DELETE FROM feature_cache WHERE account_id = ?", (event.account_id,))
