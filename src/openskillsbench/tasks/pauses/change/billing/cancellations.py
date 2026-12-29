from billing import (
    accounts,
    audit,
    credits,
    events,
    invoices,
    members,
    notices,
    pauses,
    plans,
    proration,
    subscriptions,
)
from billing.context import Context
from billing.dates import show
from billing.db import update
from billing.errors import Conflict
from billing.states import Status
from billing.subscriptions import Subscription
from billing.work import each


def cancel_at_end(ctx: Context, subscription: Subscription, actor: str) -> Subscription:
    """Let a subscription run until the end of what was paid for."""
    if subscription.status not in (Status.TRIAL, Status.ACTIVE):
        raise Conflict("Only a running subscription can end at its renewal date.")
    update(ctx.db, "subscriptions", subscription.id, cancel_on=subscription.period_end)
    notices.drop(ctx, subscription.id, "trial_ending", "renewal_soon")
    audit.write(ctx, actor, "subscription.cancel_planned", subscription.account_id)
    return subscriptions.get(ctx, subscription.id)


def keep(ctx: Context, subscription: Subscription, actor: str) -> Subscription:
    """Undo `cancel_at_end`, as long as the subscription has not ended."""
    if subscription.status is Status.CANCELLED or not subscription.cancel_on:
        raise Conflict("This subscription is not about to end.")
    update(ctx.db, "subscriptions", subscription.id, cancel_on=None)
    audit.write(ctx, actor, "subscription.kept", subscription.account_id)
    return subscriptions.get(ctx, subscription.id)


def cancel_now(ctx: Context, subscription: Subscription, actor: str) -> Subscription:
    """End a subscription today. Paid days that are left become credit."""
    if subscription.status is Status.CANCELLED:
        raise Conflict("This subscription has ended already.")
    debts = invoices.unpaid(ctx, subscription.id)
    for invoice in debts:
        invoices.void(ctx, invoice)
    if not debts and subscription.status is not Status.TRIAL:
        last_day = accounts.today(ctx, subscription.account_id)
        if subscription.status is Status.PAUSED:
            last_day = pauses.latest(ctx, subscription.id).paused_on
        unused = proration.unused(ctx, subscription, last_day)
        if unused:
            credits.give(ctx, subscription.account_id, unused, "Days left at cancellation")
    return end(ctx, subscription, actor)


def end(ctx: Context, subscription: Subscription, actor: str) -> Subscription:
    today = accounts.today(ctx, subscription.account_id)
    notices.drop(ctx, subscription.id, "trial_ending", "renewal_soon", "pause_ending")
    notices.queue(
        ctx,
        subscription.account_id,
        "cancelled",
        f"cancelled-{subscription.id}",
        subscription.id,
        plan=plans.get(subscription.plan).name,
        ended_on=show(today),
    )
    members.take_all_seats(ctx, subscription.account_id)
    update(ctx.db, "subscriptions", subscription.id, cancel_on=None, next_seats=None)
    ended = subscriptions.set_status(ctx, subscription, Status.CANCELLED)
    audit.write(ctx, actor, "subscription.cancelled", subscription.account_id)
    events.publish(ctx, "subscription.cancelled", subscription.account_id, plan=ended.plan)
    return ended


def apply_due(ctx: Context) -> int:
    due = subscriptions.due(ctx, "cancel_on", Status.TRIAL, Status.ACTIVE, Status.PAST_DUE)
    return each(ctx, due, lambda _, subscription: end(ctx, subscription, "schedule"))
