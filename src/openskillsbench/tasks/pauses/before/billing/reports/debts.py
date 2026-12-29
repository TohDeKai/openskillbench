from collections import defaultdict
from datetime import date

from billing import accounts
from billing.context import Context
from billing.invoices import InvoiceStatus

AGES = (7, 14, 30)


def by_age(ctx: Context) -> dict[str, dict[str, int]]:
    """Unpaid invoices for each currency, by how many days they have been open."""
    found: dict[str, dict[str, int]] = defaultdict(lambda: dict.fromkeys(_names(), 0))
    rows = ctx.db.execute(
        "SELECT account_id, currency, total, issued_on FROM invoices WHERE status = ?",
        (InvoiceStatus.OPEN,),
    ).fetchall()
    for row in rows:
        today = accounts.today(ctx, row["account_id"])
        days = (today - date.fromisoformat(row["issued_on"])).days
        found[row["currency"]][_name(days)] += row["total"]
    return dict(found)


def _names() -> tuple[str, ...]:
    return (*(f"up to {age} days" for age in AGES), f"over {AGES[-1]} days")


def _name(days: int) -> str:
    return next((f"up to {age} days" for age in AGES if days <= age), _names()[-1])
