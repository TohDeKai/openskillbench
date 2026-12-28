from datetime import date

from billing import accounts, coupons, dates, invoices, plans, usage
from billing.context import Context
from billing.db import update
from billing.invoices import Invoice, Line
from billing.plans import Plan
from billing.subscriptions import Subscription


def begin(
    ctx: Context,
    subscription: Subscription,
    start: date,
    billing_day: int,
    plan: Plan | None = None,
) -> Invoice:
    """Start a subscription's next period and issue the invoice for it.

    The invoice also holds extra uploads from the period before.
    """
    currency = accounts.get(ctx, subscription.account_id).currency
    old = plans.get(subscription.plan)
    new = plan or old
    extra = usage.extra_lines(ctx, subscription.id, old, subscription.seats, currency)
    seats = subscription.next_seats or subscription.seats
    end = dates.add_months(start, new.months, billing_day)
    discount = coupons.discount_for(ctx, subscription.id)
    update(
        ctx.db,
        "subscriptions",
        subscription.id,
        plan=new.code,
        seats=seats,
        next_seats=None,
        period_start=start,
        period_end=end,
        billing_day=billing_day,
        discount=discount,
    )
    text = f"{new.name}, {dates.show(start)} to {dates.show(end)}"
    invoice = invoices.create(
        ctx,
        subscription.account_id,
        subscription.id,
        [Line(text, seats, new.prices[currency]), *extra],
        discount,
    )
    usage.mark_billed(ctx, subscription.id, invoice.id)
    return invoice
