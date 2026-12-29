from typing import Any

from billing import accounts, cancellations, changes, plans, signup, subscriptions, trials, usage
from billing.api import views
from billing.api.request import Request
from billing.context import Context
from billing.money import show as show_amount
from billing.subscriptions import Subscription

MOST_SEATS = 5000


def load(ctx: Context, request: Request) -> Subscription:
    """The subscription in the path, if the caller may see it."""
    found = subscriptions.get(ctx, request.ids["subscription"])
    request.for_account(found.account_id)
    return found


def list_plans(ctx: Context, request: Request) -> Any:
    currency = accounts.get(ctx, request.for_account(request.ids["account"])).currency
    return [
        {
            "code": plan.code,
            "name": plan.name,
            "months": plan.months,
            "price": show_amount(plan.prices[currency], currency),
            "features": list(plan.features),
        }
        for plan in plans.PLANS.values()
    ]


def start(ctx: Context, request: Request) -> Any:
    started = signup.start(
        ctx,
        request.for_account(request.ids["account"]),
        request.text("plan"),
        request.whole("seats", 1, MOST_SEATS),
        request.caller.name,
        request.text("coupon", default=""),
    )
    return views.subscription(ctx, started)


def show(ctx: Context, request: Request) -> Any:
    return views.subscription(ctx, load(ctx, request))


def change_seats(ctx: Context, request: Request) -> Any:
    seats = request.whole("seats", 1, MOST_SEATS)
    changed = changes.change_seats(ctx, load(ctx, request), seats, request.caller.name)
    return views.subscription(ctx, changed)


def change_plan(ctx: Context, request: Request) -> Any:
    plan = request.text("plan")
    changed = changes.change_plan(ctx, load(ctx, request), plan, request.caller.name)
    return views.subscription(ctx, changed)


def buy_now(ctx: Context, request: Request) -> Any:
    return views.subscription(ctx, trials.buy_now(ctx, load(ctx, request)))


def cancel(ctx: Context, request: Request) -> Any:
    subscription, actor = load(ctx, request), request.caller.name
    if request.text("when", default="end") == "now":
        return views.subscription(ctx, cancellations.cancel_now(ctx, subscription, actor))
    return views.subscription(ctx, cancellations.cancel_at_end(ctx, subscription, actor))


def keep(ctx: Context, request: Request) -> Any:
    kept = cancellations.keep(ctx, load(ctx, request), request.caller.name)
    return views.subscription(ctx, kept)


def record_usage(ctx: Context, request: Request) -> Any:
    subscription = load(ctx, request)
    is_new = usage.record(
        ctx,
        subscription.id,
        subscription.status,
        request.whole("units", 1, 1_000_000),
        accounts.today(ctx, subscription.account_id),
        request.text("reference"),
    )
    return {"recorded": is_new}


def show_usage(ctx: Context, request: Request) -> Any:
    subscription = load(ctx, request)
    included = plans.get(subscription.plan).uploads * subscription.seats
    return {"used": usage.not_billed(ctx, subscription.id), "included": included}
