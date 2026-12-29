"""The statuses a subscription has had. Reports look back in time with this."""

from datetime import date

from billing.context import Context
from billing.db import insert
from billing.states import Status


def record(ctx: Context, subscription_id: int, status: Status, day: date) -> None:
    insert(
        ctx.db,
        "status_changes",
        subscription_id=subscription_id,
        status=status,
        changed_on=day,
    )


def status_on(ctx: Context, subscription_id: int, day: date) -> Status | None:
    """The status at the end of a day, or None if there was no subscription yet."""
    row = ctx.db.execute(
        "SELECT status FROM status_changes WHERE subscription_id = ? AND changed_on <= ? "
        "ORDER BY id DESC LIMIT 1",
        (subscription_id, day.isoformat()),
    ).fetchone()
    return Status(row["status"]) if row else None
