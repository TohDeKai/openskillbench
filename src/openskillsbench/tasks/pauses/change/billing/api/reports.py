from typing import Any

from billing import exports
from billing.api.request import Request
from billing.context import Context
from billing.reports import churn, debts, pauses, recurring, takings, uploads


def show_recurring(ctx: Context, request: Request) -> Any:
    request.staff_only()
    return recurring.on(ctx, ctx.clock.now().date())


def show_churn(ctx: Context, request: Request) -> Any:
    request.staff_only()
    found = churn.in_month(ctx, request.month())
    return {"at_start": found.at_start, "lost": found.lost, "percent": found.percent}


def show_takings(ctx: Context, request: Request) -> Any:
    request.staff_only()
    return takings.in_month(ctx, request.month())


def show_debts(ctx: Context, request: Request) -> Any:
    request.staff_only()
    return debts.by_age(ctx)


def show_pauses(ctx: Context, request: Request) -> Any:
    request.staff_only()
    return [vars(group) for group in pauses.in_month(ctx, request.month())]


def show_uploads(ctx: Context, request: Request) -> Any:
    request.staff_only()
    return [vars(found) for found in uploads.busiest(ctx, request.month())]


def export_subscriptions(ctx: Context, request: Request) -> Any:
    request.staff_only()
    return exports.subscriptions_file(ctx)


def export_invoices(ctx: Context, request: Request) -> Any:
    request.staff_only()
    return exports.invoices_file(ctx, request.month())
