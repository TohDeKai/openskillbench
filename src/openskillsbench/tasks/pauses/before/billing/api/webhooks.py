from typing import Any

from billing import webhooks
from billing.api.request import Request
from billing.context import Context


def add(ctx: Context, request: Request) -> Any:
    account_id = request.for_account(request.ids["account"])
    endpoint_id, secret = webhooks.add_endpoint(ctx, account_id, request.text("url"))
    return {"id": endpoint_id, "secret": secret}


def remove(ctx: Context, request: Request) -> Any:
    account_id = request.for_account(request.ids["account"])
    webhooks.remove_endpoint(ctx, account_id, request.ids["endpoint"])
    return {}
