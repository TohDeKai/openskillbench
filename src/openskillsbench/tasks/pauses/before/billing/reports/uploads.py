from dataclasses import dataclass
from datetime import date

from billing import dates
from billing.context import Context


@dataclass(frozen=True)
class Uploader:
    account_id: int
    name: str
    uploads: int
    busiest_day: str


def busiest(ctx: Context, month: date, limit: int = 10) -> list[Uploader]:
    """The accounts that uploaded the most in a month, and the day on which each did most."""
    first, after = dates.month_of(month)
    rows = ctx.db.execute(
        "WITH days AS ("
        "  SELECT s.account_id, u.used_on, SUM(u.units) AS units "
        "  FROM usage u JOIN subscriptions s ON s.id = u.subscription_id "
        "  WHERE u.used_on >= ? AND u.used_on < ? GROUP BY s.account_id, u.used_on"
        ") "
        "SELECT d.account_id, a.name, SUM(d.units) AS uploads, "
        "(SELECT used_on FROM days o WHERE o.account_id = d.account_id "
        " ORDER BY units DESC, used_on LIMIT 1) AS busiest_day "
        "FROM days d JOIN accounts a ON a.id = d.account_id "
        "GROUP BY d.account_id ORDER BY uploads DESC, d.account_id LIMIT ?",
        (first.isoformat(), after.isoformat(), limit),
    )
    return [Uploader(**dict(row)) for row in rows]
