"""Requests from the staff website."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from shop.models import OrderError, Reason
from shop.orders import cancel_order, place_order, ship_order
from shop.packing import packing_slip, to_reorder
from shop.payments import Gateway, PaymentError
from shop.refunds import refund_order
from shop.staff import NotAllowed, Role, Staff, check_role
from shop.store import Store

Body = dict[str, Any]


class BadRequest(Exception):
    """The body is missing something or has the wrong type."""


@dataclass(frozen=True)
class Response:
    status: int
    body: Body


@dataclass(frozen=True)
class App:
    store: Store
    gateway: Gateway
    now: Callable[[], datetime]

    def handle(self, staff: Staff, route: str, body: Body) -> Response:
        if route not in ROUTES:
            return Response(404, {"error": "Not found."})
        try:
            return Response(200, ROUTES[route](self, staff, body))
        except BadRequest as error:
            return Response(400, {"error": str(error)})
        except NotAllowed as error:
            return Response(403, {"error": str(error)})
        except (OrderError, PaymentError) as error:
            return Response(409, {"error": str(error)})


def _place(app: App, staff: Staff, body: Body) -> Body:
    order = place_order(
        app.store,
        app.gateway,
        customer=_text(body, "customer"),
        items=_items(body),
        delivery=_text(body, "delivery"),
        coupon=_text(body, "coupon") if "coupon" in body else None,
        now=app.now(),
    )
    return {"order_id": order.id, "total_cents": order.total_cents}


def _ship(app: App, staff: Staff, body: Body) -> Body:
    order = ship_order(app.store, _text(body, "order_id"), app.now())
    return {"order_id": order.id}


def _cancel(app: App, staff: Staff, body: Body) -> Body:
    order = cancel_order(app.store, app.gateway, staff, _text(body, "order_id"), app.now())
    return {"order_id": order.id}


def _refund(app: App, staff: Staff, body: Body) -> Body:
    check_role(staff, Role.SUPPORT)
    refund = refund_order(
        app.store,
        app.gateway,
        staff,
        order_id=_text(body, "order_id"),
        items=_items(body),
        reason=_reason(body),
        now=app.now(),
    )
    return {"refund_id": refund.id, "amount_cents": refund.amount_cents}


def _refunds(app: App, staff: Staff, body: Body) -> Body:
    order = app.store.order(_text(body, "order_id"))
    refunds = app.store.refunds_for(order.id)
    return {
        "refunds": [
            {
                "refund_id": refund.id,
                "items": {line.sku: line.quantity for line in refund.lines},
                "amount_cents": refund.amount_cents,
                "reason": refund.reason.value,
            }
            for refund in refunds
        ],
        "total_cents": sum(refund.amount_cents for refund in refunds),
    }


def _slip(app: App, staff: Staff, body: Body) -> Body:
    return {"rows": packing_slip(app.store, app.store.order(_text(body, "order_id")))}


def _reorder(app: App, staff: Staff, body: Body) -> Body:
    return {"units": to_reorder(app.store, _whole_number(body.get("keep"), "keep"))}


ROUTES: dict[str, Callable[[App, Staff, Body], Body]] = {
    "POST /orders": _place,
    "POST /orders/ship": _ship,
    "POST /orders/cancel": _cancel,
    "POST /orders/refund": _refund,
    "GET /orders/refunds": _refunds,
    "GET /orders/slip": _slip,
    "GET /stock/reorder": _reorder,
}


def _text(body: Body, name: str) -> str:
    value = body.get(name)
    if not isinstance(value, str) or not value.strip():
        raise BadRequest(f"{name} is missing.")
    return value.strip()


def _whole_number(value: object, name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise BadRequest(f"{name} must be a whole number.")
    return value


def _items(body: Body) -> dict[str, int]:
    items = body.get("items")
    if not isinstance(items, dict):
        raise BadRequest("items must map a product code to a quantity.")
    return {sku: _whole_number(quantity, f"items.{sku}") for sku, quantity in items.items()}


def _reason(body: Body) -> Reason:
    try:
        return Reason(_text(body, "reason"))
    except ValueError:
        choices = ", ".join(reason.value for reason in Reason)
        raise BadRequest(f"reason must be one of: {choices}.") from None
