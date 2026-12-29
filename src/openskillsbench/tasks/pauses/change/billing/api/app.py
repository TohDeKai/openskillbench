import logging
import re
from collections.abc import Callable
from dataclasses import replace
from typing import Any

from billing.api import (
    accounts,
    documents,
    keys,
    members,
    pauses,
    reports,
    subscriptions,
    webhooks,
)
from billing.api.request import Request, Response
from billing.context import Context
from billing.db import transaction
from billing.errors import BillingError

log = logging.getLogger("billing")

Handler = Callable[[Context, Request], Any]

ROUTES: dict[str, Handler] = {
    "POST /accounts": accounts.open_account,
    "GET /accounts": accounts.search,
    "GET /accounts/{account}": accounts.show,
    "PUT /accounts/{account}/contact": accounts.change_contact,
    "PUT /accounts/{account}/card": accounts.change_card,
    "GET /accounts/{account}/address": documents.show_address,
    "PUT /accounts/{account}/address": documents.save_address,
    "POST /accounts/{account}/close": accounts.close,
    "POST /accounts/{account}/erase": accounts.erase,
    "GET /accounts/{account}/invoices": accounts.list_invoices,
    "GET /invoices/{invoice}/document": documents.show_invoice,
    "GET /accounts/{account}/features": accounts.list_features,
    "GET /accounts/{account}/personal-data": accounts.show_personal_data,
    "POST /accounts/{account}/credits": accounts.give_credit,
    "GET /accounts/{account}/history": accounts.show_history,
    "GET /accounts/{account}/comments": accounts.list_comments,
    "POST /accounts/{account}/comments": accounts.add_comment,
    "GET /accounts/{account}/members": members.list_all,
    "POST /accounts/{account}/members": members.invite,
    "POST /accounts/{account}/members/import": members.add_from_file,
    "DELETE /accounts/{account}/members/{member}": members.remove,
    "PUT /accounts/{account}/members/{member}/seat": members.give_seat,
    "DELETE /accounts/{account}/members/{member}/seat": members.take_seat,
    "GET /accounts/{account}/keys": keys.list_all,
    "POST /accounts/{account}/keys": keys.create,
    "DELETE /accounts/{account}/keys/{key}": keys.revoke,
    "POST /accounts/{account}/webhooks": webhooks.add,
    "DELETE /accounts/{account}/webhooks/{endpoint}": webhooks.remove,
    "GET /accounts/{account}/plans": subscriptions.list_plans,
    "POST /accounts/{account}/subscriptions": subscriptions.start,
    "GET /subscriptions/{subscription}": subscriptions.show,
    "PUT /subscriptions/{subscription}/seats": subscriptions.change_seats,
    "PUT /subscriptions/{subscription}/plan": subscriptions.change_plan,
    "POST /subscriptions/{subscription}/buy-now": subscriptions.buy_now,
    "POST /subscriptions/{subscription}/cancel": subscriptions.cancel,
    "POST /subscriptions/{subscription}/keep": subscriptions.keep,
    "POST /subscriptions/{subscription}/pause": pauses.start,
    "POST /subscriptions/{subscription}/resume": pauses.end,
    "GET /subscriptions/{subscription}/pauses": pauses.list_all,
    "GET /subscriptions/{subscription}/usage": subscriptions.show_usage,
    "POST /subscriptions/{subscription}/usage": subscriptions.record_usage,
    "GET /reports/recurring": reports.show_recurring,
    "GET /reports/churn": reports.show_churn,
    "GET /reports/takings": reports.show_takings,
    "GET /reports/debts": reports.show_debts,
    "GET /reports/uploads": reports.show_uploads,
    "GET /reports/pauses": reports.show_pauses,
    "GET /exports/subscriptions": reports.export_subscriptions,
    "GET /exports/invoices": reports.export_invoices,
}


def _pattern(route: str) -> re.Pattern[str]:
    return re.compile(re.sub(r"\{(\w+)\}", r"(?P<\1>[0-9]{1,15})", route))


_PATTERNS = [(_pattern(route), handler) for route, handler in ROUTES.items()]


def handle(ctx: Context, request: Request) -> Response:
    """Answer one request. A request that fails changes nothing."""
    for pattern, handler in _PATTERNS:
        if match := pattern.fullmatch(f"{request.method} {request.path}"):
            ids = {name: int(number) for name, number in match.groupdict().items()}
            return _run(ctx, handler, replace(request, ids=ids))
    return Response(404, {"error": "There is nothing here."})


def _run(ctx: Context, handler: Handler, request: Request) -> Response:
    try:
        with transaction(ctx.db):
            return Response(200, handler(ctx, request))
    except BillingError as error:
        return Response(error.status, {"error": str(error)})
    except Exception:
        log.exception("%s %s failed", request.method, request.path)
        return Response(500, {"error": "Something went wrong on our side."})
