from typing import Any

from billing import pauses
from billing.api import views
from billing.api.request import Request
from billing.api.subscriptions import load
from billing.context import Context


def start(ctx: Context, request: Request) -> Any:
    subscription = load(ctx, request)
    months = request.whole("months", 1, pauses.MOST_MONTHS)
    note = request.text("note", default="")
    paused = pauses.pause(ctx, subscription, months, note, request.caller.name)
    return views.subscription(ctx, paused)


def end(ctx: Context, request: Request) -> Any:
    resumed = pauses.resume(ctx, load(ctx, request), request.caller.name)
    return views.subscription(ctx, resumed)


def list_all(ctx: Context, request: Request) -> Any:
    found = pauses.of_subscription(ctx, load(ctx, request).id)
    return [views.pause(it) for it in found]
