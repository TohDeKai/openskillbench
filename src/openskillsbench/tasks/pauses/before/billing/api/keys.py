from typing import Any

from billing import keys
from billing.api.request import Request
from billing.context import Context
from billing.keys import Key


def _view(key: Key) -> dict[str, Any]:
    return {"id": key.id, "name": key.name, "ending": key.ending, "is_revoked": key.is_revoked}


def create(ctx: Context, request: Request) -> Any:
    account_id = request.for_account(request.ids["account"])
    key, secret = keys.create(ctx, account_id, request.text("name"), request.caller.name)
    return {**_view(key), "key": secret}


def list_all(ctx: Context, request: Request) -> Any:
    account_id = request.for_account(request.ids["account"])
    return [_view(key) for key in keys.of_account(ctx, account_id)]


def revoke(ctx: Context, request: Request) -> Any:
    account_id = request.for_account(request.ids["account"])
    keys.revoke(ctx, account_id, request.ids["key"], request.caller.name)
    return {}
