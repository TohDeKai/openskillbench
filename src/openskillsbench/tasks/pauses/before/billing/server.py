"""Speaks HTTP, as a WSGI application.

The Fieldnote app and the staff console send the service token, and say on whose behalf they
ask. Customers' own programs send one of their keys.
"""

import hmac
import json
import time
from collections.abc import Callable, Iterable
from http import HTTPStatus
from typing import Any

from billing import keys
from billing.api.app import handle
from billing.api.request import Caller, Request, Response
from billing.context import Context
from billing.errors import BillingError, Forbidden, Invalid
from billing.limits import Limiter

LARGEST_BODY = 1_000_000

Environ = dict[str, Any]
StartResponse = Callable[[str, list[tuple[str, str]]], object]


class Server:
    def __init__(self, open_context: Callable[[], Context], service_token: str) -> None:
        self._open_context = open_context
        self._service_token = service_token
        self._limiter = Limiter(per_second=5, burst=50, time=time.monotonic)

    def __call__(self, environ: Environ, start_response: StartResponse) -> Iterable[bytes]:
        ctx = self._open_context()
        try:
            answer = self.answer(ctx, environ)
        finally:
            ctx.db.close()
        is_text = isinstance(answer.body, str)
        content = answer.body if is_text else json.dumps(answer.body)
        data = content.encode()
        status = HTTPStatus(answer.status)
        kind = "text/plain" if is_text else "application/json"
        start_response(
            f"{status.value} {status.phrase}",
            [
                ("Content-Type", f"{kind}; charset=utf-8"),
                ("Content-Length", str(len(data))),
                ("Cache-Control", "no-store"),
            ],
        )
        return [data]

    def answer(self, ctx: Context, environ: Environ) -> Response:
        try:
            caller = self._caller(ctx, environ)
            if caller.account_id and not self._limiter.allows(str(caller.account_id)):
                self._limiter.forget_idle()
                return Response(429, {"error": "Too many requests. Try again in a moment."})
            body = _body(environ)
        except BillingError as error:
            return Response(error.status, {"error": str(error)})
        path = environ.get("PATH_INFO", "/")
        return handle(ctx, Request(environ["REQUEST_METHOD"], path, caller, body))

    def _caller(self, ctx: Context, environ: Environ) -> Caller:
        kind, _, secret = environ.get("HTTP_AUTHORIZATION", "").partition(" ")
        if kind != "Bearer" or not secret:
            raise Forbidden("Send a token or a key.")
        if not hmac.compare_digest(secret.encode(), self._service_token.encode()):
            return Caller("API key", keys.account_for(ctx, secret))
        name = environ.get("HTTP_FIELDNOTE_USER", "")
        account = environ.get("HTTP_FIELDNOTE_ACCOUNT", "")
        if not name or not (account == "staff" or account.isdecimal()):
            raise Invalid("Say who asks, and for which account.")
        return Caller(name) if account == "staff" else Caller(name, int(account))


def _body(environ: Environ) -> dict[str, Any]:
    try:
        size = int(environ.get("CONTENT_LENGTH") or 0)
    except ValueError as error:
        raise Invalid("The length of the body is not a number.") from error
    if size > LARGEST_BODY:
        raise Invalid("The body is too large.")
    if size <= 0:
        return {}
    try:
        body = json.loads(environ["wsgi.input"].read(size))
    except ValueError as error:
        raise Invalid("The body is not JSON.") from error
    if not isinstance(body, dict):
        raise Invalid("The body must be a JSON object.")
    return body
