"""Uploads. A plan includes some for each seat, and the rest is billed at the next renewal."""

from datetime import date

from billing import plans
from billing.context import Context
from billing.errors import Conflict, Invalid
from billing.invoices import Line
from billing.states import Status

PACK = 100


def record(
    ctx: Context, subscription_id: int, status: Status, units: int, day: date, reference: str
) -> bool:
    """Write uploads down. The app may send the same ones again, with the same reference."""
    if units < 1:
        raise Invalid("Report 1 upload or more.")
    if status not in (Status.TRIAL, Status.ACTIVE, Status.PAST_DUE):
        raise Conflict("This subscription cannot be used at the moment.")
    done = ctx.db.execute(
        "INSERT OR IGNORE INTO usage (subscription_id, units, used_on, reference) "
        "VALUES (?, ?, ?, ?)",
        (subscription_id, units, day.isoformat(), reference),
    )
    return done.rowcount == 1


def not_billed(ctx: Context, subscription_id: int) -> int:
    row = ctx.db.execute(
        "SELECT COALESCE(SUM(units), 0) AS units FROM usage "
        "WHERE subscription_id = ? AND invoice_id IS NULL",
        (subscription_id,),
    ).fetchone()
    return int(row["units"])


def extra_lines(
    ctx: Context, subscription_id: int, plan: plans.Plan, seats: int, currency: str
) -> list[Line]:
    """What to add to an invoice for uploads that the plan did not include."""
    extra = not_billed(ctx, subscription_id) - plan.uploads * seats
    if extra <= 0:
        return []
    packs = (extra + PACK - 1) // PACK
    return [Line(f"{extra} extra uploads", packs, plan.extra_uploads[currency])]


def mark_billed(ctx: Context, subscription_id: int, invoice_id: int) -> None:
    ctx.db.execute(
        "UPDATE usage SET invoice_id = ? WHERE subscription_id = ? AND invoice_id IS NULL",
        (invoice_id, subscription_id),
    )
