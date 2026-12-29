"""Emails that go out some days before a renewal."""

from datetime import timedelta

from billing import accounts, notices, plans, subscriptions
from billing.context import Context
from billing.dates import show
from billing.states import Status
from billing.subscriptions import Subscription
from billing.work import each

MONTHLY = timedelta(days=3)
YEARLY = timedelta(days=21)


def queue_due(ctx: Context) -> int:
    return each(ctx, [it for it in subscriptions.everything(ctx) if _is_due(ctx, it)], _remind)


def _is_due(ctx: Context, subscription: Subscription) -> bool:
    if subscription.status in (Status.TRIAL, Status.PAUSED, Status.CANCELLED):
        return False
    if subscription.cancel_on:
        return False
    today = accounts.today(ctx, subscription.account_id)
    ahead = MONTHLY if plans.get(subscription.plan).months == 1 else YEARLY
    return today < subscription.period_end <= today + ahead


def _remind(ctx: Context, subscription: Subscription) -> None:
    notices.queue(
        ctx,
        subscription.account_id,
        "renewal_soon",
        f"renewal-{subscription.id}-{subscription.period_end}",
        subscription.id,
        plan=plans.get(subscription.plan).name,
        renews_on=show(subscription.period_end),
    )
