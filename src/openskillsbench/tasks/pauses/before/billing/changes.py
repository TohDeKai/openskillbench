"""Changes that a customer makes to a running subscription."""

from billing import (
    accounts,
    audit,
    credits,
    events,
    invoices,
    members,
    notices,
    payments,
    periods,
    plans,
    proration,
    subscriptions,
)
from billing.context import Context
from billing.dates import show
from billing.db import update
from billing.errors import CardDeclined, Conflict, Invalid
from billing.invoices import Line
from billing.states import Status
from billing.subscriptions import Subscription


def change_seats(ctx: Context, subscription: Subscription, seats: int, actor: str) -> Subscription:
    """More seats start now and are charged now. Fewer seats start at the next renewal."""
    if subscription.status not in (Status.TRIAL, Status.ACTIVE):
        raise Conflict("Seats can only be changed while the subscription is running.")
    if seats < 1:
        raise Invalid("A subscription has 1 seat or more.")
    used = members.seats_used(ctx, subscription.account_id)
    if seats < used:
        raise Conflict(f"{used} seats are in use. Take some back first.")
    if subscription.status is Status.TRIAL or seats == subscription.seats:
        update(ctx.db, "subscriptions", subscription.id, seats=seats, next_seats=None)
    elif seats < subscription.seats:
        update(ctx.db, "subscriptions", subscription.id, next_seats=seats)
    else:
        update(ctx.db, "subscriptions", subscription.id, seats=seats, next_seats=None)
        _charge_for_more(ctx, subscription, seats - subscription.seats)
    audit.write(ctx, actor, "subscription.seats_changed", subscription.account_id, str(seats))
    events.publish(ctx, "subscription.changed", subscription.account_id, seats=seats)
    return subscriptions.get(ctx, subscription.id)


def _charge_for_more(ctx: Context, subscription: Subscription, extra: int) -> None:
    account = accounts.get(ctx, subscription.account_id)
    price = plans.get(subscription.plan).prices[account.currency]
    today = ctx.clock.today(account.zone)
    amount = proration.rest_of_period(subscription, price * extra, today)
    text = f"{extra} more seats until {show(subscription.period_end)}"
    invoice = invoices.create(
        ctx, account.id, subscription.id, [Line(text, 1, amount)], subscription.discount
    )
    if not payments.collect(ctx, invoice):
        raise CardDeclined(payments.last_problem(ctx, invoice.id))


def change_plan(
    ctx: Context, subscription: Subscription, plan_code: str, actor: str
) -> Subscription:
    """Switch plans now. Days that are left of the old plan become credit."""
    plan = plans.get(plan_code)
    if subscription.status not in (Status.TRIAL, Status.ACTIVE):
        raise Conflict("The plan can only be changed while the subscription is running.")
    if subscription.cancel_on:
        raise Conflict("This subscription is about to end. Keep it before changing the plan.")
    if plan.code == subscription.plan:
        raise Conflict(f"This subscription is on {plan.name} already.")
    if subscription.status is Status.TRIAL:
        update(ctx.db, "subscriptions", subscription.id, plan=plan.code)
    else:
        _switch_now(ctx, subscription, plan)
    audit.write(ctx, actor, "subscription.plan_changed", subscription.account_id, plan.name)
    events.publish(ctx, "subscription.changed", subscription.account_id, plan=plan.code)
    return subscriptions.get(ctx, subscription.id)


def _switch_now(ctx: Context, subscription: Subscription, plan: plans.Plan) -> None:
    today = accounts.today(ctx, subscription.account_id)
    unused = proration.unused(ctx, subscription, today)
    if unused:
        old = plans.get(subscription.plan)
        credits.give(ctx, subscription.account_id, unused, f"Days left of {old.name}")
    notices.drop(ctx, subscription.id, "renewal_soon")
    invoice = periods.begin(ctx, subscription, today, today.day, plan)
    if not payments.collect(ctx, invoice):
        raise CardDeclined(payments.last_problem(ctx, invoice.id))
