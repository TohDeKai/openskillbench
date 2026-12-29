from datetime import timedelta

from billing import (
    accounts,
    audit,
    coupons,
    events,
    history,
    notices,
    payments,
    periods,
    plans,
    subscriptions,
)
from billing.context import Context
from billing.dates import add_months, show
from billing.db import insert
from billing.errors import CardDeclined, Conflict, Invalid
from billing.states import Status
from billing.subscriptions import Subscription

TRIAL_WARNING = timedelta(days=3)


def start(
    ctx: Context, account_id: int, plan_code: str, seats: int, actor: str, coupon: str = ""
) -> Subscription:
    """Start a subscription, with a free trial if the plan has one and the customer is new."""
    account = accounts.get(ctx, account_id)
    if account.closed_on:
        raise Conflict("This account is closed.")
    if subscriptions.current(ctx, account_id):
        raise Conflict("This account has a subscription already.")
    if seats < 1:
        raise Invalid("A subscription has 1 seat or more.")
    plan = plans.get(plan_code)
    today = ctx.clock.today(account.zone)
    is_trial = plan.trial_days > 0 and not subscriptions.of_account(ctx, account_id)
    status = Status.TRIAL if is_trial else Status.ACTIVE
    end = today + timedelta(days=plan.trial_days) if is_trial else add_months(today, plan.months)
    subscription_id = insert(
        ctx.db,
        "subscriptions",
        account_id=account_id,
        plan=plan.code,
        seats=seats,
        status=status,
        period_start=today,
        period_end=end,
        billing_day=end.day if is_trial else today.day,
    )
    history.record(ctx, subscription_id, status, today)
    if coupon:
        coupons.redeem(ctx, subscription_id, coupon, today)
    if is_trial:
        _announce_trial(ctx, subscriptions.get(ctx, subscription_id), plan.name)
    else:
        _take_first_payment(ctx, subscriptions.get(ctx, subscription_id))
        notices.queue(
            ctx,
            account_id,
            "welcome",
            f"welcome-{subscription_id}",
            subscription_id,
            plan=plan.name,
            renews_on=show(end),
        )
    audit.write(ctx, actor, "subscription.started", account_id, f"{plan.name}, {seats} seats")
    events.publish(ctx, "subscription.started", account_id, plan=plan.code, seats=seats)
    return subscriptions.get(ctx, subscription_id)


def _announce_trial(ctx: Context, subscription: Subscription, plan_name: str) -> None:
    ends_on = show(subscription.period_end)
    notices.queue(
        ctx,
        subscription.account_id,
        "trial_started",
        f"trial-started-{subscription.id}",
        subscription.id,
        plan=plan_name,
        ends_on=ends_on,
    )
    notices.queue(
        ctx,
        subscription.account_id,
        "trial_ending",
        f"trial-ending-{subscription.id}",
        subscription.id,
        send_on=subscription.period_end - TRIAL_WARNING,
        ends_on=ends_on,
    )


def _take_first_payment(ctx: Context, subscription: Subscription) -> None:
    invoice = periods.begin(ctx, subscription, subscription.period_start, subscription.billing_day)
    if not payments.collect(ctx, invoice):
        raise CardDeclined(payments.last_problem(ctx, invoice.id))
