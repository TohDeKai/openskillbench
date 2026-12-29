"""How things look in a response."""

from typing import Any

from billing import coupons, invoices, pauses, plans
from billing.accounts import Account
from billing.context import Context
from billing.invoices import Invoice
from billing.members import Member
from billing.money import show
from billing.pauses import Pause
from billing.states import Status
from billing.subscriptions import Subscription


def account(it: Account) -> dict[str, Any]:
    return {
        "id": it.id,
        "name": it.name,
        "email": it.email,
        "currency": it.currency,
        "zone": it.zone,
        "region": it.region,
        "has_card": bool(it.card),
        "closed_on": it.closed_on.isoformat() if it.closed_on else None,
    }


def subscription(ctx: Context, it: Subscription) -> dict[str, Any]:
    renews = it.status not in (Status.PAUSED, Status.CANCELLED) and not it.cancel_on
    is_paused = it.status is Status.PAUSED
    return {
        "id": it.id,
        "account_id": it.account_id,
        "plan": it.plan,
        "plan_name": plans.get(it.plan).name,
        "seats": it.seats,
        "next_seats": it.next_seats,
        "status": it.status.value,
        "renews_on": it.period_end.isoformat() if renews else None,
        "ends_on": it.cancel_on.isoformat() if it.cancel_on else None,
        "paused_until": pauses.latest(ctx, it.id).resume_on.isoformat() if is_paused else None,
        "discounted_periods_left": coupons.periods_left(ctx, it.id),
    }


def invoice(ctx: Context, it: Invoice) -> dict[str, Any]:
    return {
        "number": it.number,
        "status": it.status.value,
        "issued_on": it.issued_on.isoformat(),
        "paid_on": it.paid_on.isoformat() if it.paid_on else None,
        "total": it.total,
        "shown_total": show(it.total, it.currency),
        "currency": it.currency,
        "lines": [
            {"text": line.text, "quantity": line.quantity, "amount": line.amount}
            for line in invoices.lines_of(ctx, it.id)
        ],
        "discount": it.discount,
        "tax": it.tax,
        "credit": it.credit,
    }


def member(it: Member) -> dict[str, Any]:
    return {"id": it.id, "email": it.email, "role": it.role.value, "has_seat": it.has_seat}


def pause(it: Pause) -> dict[str, Any]:
    return {
        "months": it.months,
        "note": it.note,
        "paused_on": it.paused_on.isoformat(),
        "resume_on": it.resume_on.isoformat(),
        "resumed_on": it.resumed_on.isoformat() if it.resumed_on else None,
    }
