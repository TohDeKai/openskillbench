from datetime import date

from billing import dates
from billing.context import Context
from billing.invoices import InvoiceStatus


def in_month(ctx: Context, month: date) -> dict[str, dict[str, int]]:
    """What was paid in a month, and the tax in it, for each currency."""
    first, after = dates.month_of(month)
    rows = ctx.db.execute(
        "SELECT currency, SUM(total) AS paid, SUM(tax) AS tax, COUNT(*) AS invoices "
        "FROM invoices WHERE status = ? AND paid_on >= ? AND paid_on < ? "
        "GROUP BY currency ORDER BY currency",
        (InvoiceStatus.PAID, first.isoformat(), after.isoformat()),
    )
    return {
        row["currency"]: {"paid": row["paid"], "tax": row["tax"], "invoices": row["invoices"]}
        for row in rows
    }
