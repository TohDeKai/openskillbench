from billing import dunning, events, payments, periods, subscriptions
from billing.context import Context
from billing.states import Status
from billing.subscriptions import Subscription
from billing.work import each


def renew_due(ctx: Context) -> int:
    return each(ctx, subscriptions.due(ctx, "period_end", Status.ACTIVE), renew)


def renew(ctx: Context, subscription: Subscription) -> None:
    """Start the next period on the day the last one ends, and charge for it."""
    invoice = periods.begin(ctx, subscription, subscription.period_end, subscription.billing_day)
    if payments.collect(ctx, invoice):
        events.publish(ctx, "subscription.renewed", subscription.account_id, invoice=invoice.number)
    else:
        dunning.begin(ctx, subscriptions.get(ctx, subscription.id), invoice)
