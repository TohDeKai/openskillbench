from datetime import date

from billing import dates
from billing.context import Context
from billing.db import insert
from billing.errors import Invalid
from billing.money import WHOLE


def create(ctx: Context, code: str, discount: int, periods: int, last_day: date | None) -> None:
    """`discount` is in basis points. It lasts for a number of billing periods."""
    if not 0 < discount <= WHOLE or periods < 1:
        raise Invalid("A coupon takes off 1 to 10,000 basis points, for 1 period or more.")
    insert(
        ctx.db, "coupons", code=code.upper(), discount=discount, periods=periods, last_day=last_day
    )


def redeem(ctx: Context, subscription_id: int, code: str, today: date) -> None:
    row = ctx.db.execute("SELECT * FROM coupons WHERE code = ?", (code.strip().upper(),)).fetchone()
    last_day = dates.parse(row["last_day"]) if row else None
    if row is None or (last_day and today > last_day):
        raise Invalid(f"The coupon {code!r} is not valid.")
    insert(
        ctx.db,
        "redemptions",
        subscription_id=subscription_id,
        code=row["code"],
        periods_left=row["periods"],
    )


def discount_for(ctx: Context, subscription_id: int) -> int:
    """The basis points to take off an invoice for this subscription."""
    row = ctx.db.execute(
        "SELECT c.discount FROM redemptions r JOIN coupons c USING (code) "
        "WHERE r.subscription_id = ? AND r.periods_left > 0",
        (subscription_id,),
    ).fetchone()
    if row is None:
        return 0
    ctx.db.execute(
        "UPDATE redemptions SET periods_left = periods_left - 1 WHERE subscription_id = ?",
        (subscription_id,),
    )
    return int(row["discount"])


def periods_left(ctx: Context, subscription_id: int) -> int:
    row = ctx.db.execute(
        "SELECT periods_left FROM redemptions WHERE subscription_id = ?", (subscription_id,)
    ).fetchone()
    return int(row["periods_left"]) if row else 0
