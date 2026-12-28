from dataclasses import dataclass
from datetime import date

from billing import dates
from billing.context import Context


@dataclass(frozen=True)
class Group:
    plan: str
    currency: str
    pauses: int
    months: int
    # Before tax.
    fees: int


def in_month(ctx: Context, month: date) -> list[Group]:
    """The pauses that started in a month, and what they brought in, for each plan."""
    first, after = dates.month_of(month)
    rows = ctx.db.execute(
        "SELECT s.plan, i.currency, COUNT(*) AS pauses, SUM(p.months) AS months, "
        "SUM(i.subtotal - i.discount) AS fees "
        "FROM pauses p JOIN subscriptions s ON s.id = p.subscription_id "
        "JOIN invoices i ON i.id = p.invoice_id "
        "WHERE p.paused_on >= ? AND p.paused_on < ? "
        "GROUP BY s.plan, i.currency "
        "ORDER BY s.plan, i.currency",
        (first.isoformat(), after.isoformat()),
    )
    return [Group(**dict(row)) for row in rows]
