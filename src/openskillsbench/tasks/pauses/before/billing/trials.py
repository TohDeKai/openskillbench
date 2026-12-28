from billing import accounts, cancellations, events, notices, renewals, subscriptions
from billing.context import Context
from billing.db import update
from billing.errors import Conflict
from billing.states import Status
from billing.subscriptions import Subscription
from billing.work import each


def end_due(ctx: Context) -> int:
    return each(ctx, subscriptions.due(ctx, "period_end", Status.TRIAL), _end)


def _end(ctx: Context, subscription: Subscription) -> None:
    """Go on as a paid subscription if there is a card. Otherwise stop."""
    if accounts.get(ctx, subscription.account_id).card:
        renewals.renew(ctx, subscriptions.set_status(ctx, subscription, Status.ACTIVE))
        return
    notices.queue(
        ctx,
        subscription.account_id,
        "trial_ended",
        f"trial-ended-{subscription.id}",
        subscription.id,
    )
    cancellations.end(ctx, subscription, "schedule")


def buy_now(ctx: Context, subscription: Subscription) -> Subscription:
    """End a trial early because the customer does not want to wait."""
    if subscription.status is not Status.TRIAL:
        raise Conflict("This subscription is not on trial.")
    if not accounts.get(ctx, subscription.account_id).card:
        raise Conflict("Add a card first.")
    today = accounts.today(ctx, subscription.account_id)
    update(
        ctx.db,
        "subscriptions",
        subscription.id,
        period_end=today,
        billing_day=today.day,
        cancel_on=None,
    )
    notices.drop(ctx, subscription.id, "trial_ending")
    _end(ctx, subscriptions.get(ctx, subscription.id))
    events.publish(ctx, "subscription.changed", subscription.account_id, plan=subscription.plan)
    return subscriptions.get(ctx, subscription.id)
