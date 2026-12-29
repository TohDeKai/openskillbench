"""Monthly recurring revenue: what subscriptions bring in each month, before tax."""

from collections import Counter
from datetime import date

from billing import accounts, history, plans, subscriptions
from billing.context import Context
from billing.states import Status


def on(ctx: Context, day: date) -> dict[str, int]:
    """The amount in each currency at the end of a day, at today's plans and seats."""
    totals: Counter[str] = Counter()
    for subscription in subscriptions.everything(ctx):
        status = history.status_on(ctx, subscription.id, day)
        if status in (Status.ACTIVE, Status.PAST_DUE):
            currency = accounts.get(ctx, subscription.account_id).currency
            price = plans.monthly(plans.get(subscription.plan), currency)
            totals[currency] += price * subscription.seats
    return dict(totals)
