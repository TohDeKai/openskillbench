"""Messages for the shop's queue. Part of the app SDK 5.0.2. Do not edit this copy."""

import json
from dataclasses import dataclass
from datetime import datetime, timezone

VERSION = "5.0.2"


@dataclass(frozen=True)
class Order:
    event_id: str
    cents: int
    paid_at: float
    member: str | None = None


def paid(order):
    return _message("order.paid", order, _amount(order.cents))


def refunded(order):
    return _message("order.refunded", order, "-" + _amount(order.cents))


def _message(kind, order, total):
    paid_at = datetime.fromtimestamp(order.paid_at, timezone.utc)
    return json.dumps(
        {
            "type": kind,
            "eventId": order.event_id,
            "memberId": order.member or "",
            "total": total,
            "paidAt": paid_at.isoformat(timespec="milliseconds"),
            "sdk": VERSION,
        }
    )


def _amount(cents):
    return f"{cents // 100}.{cents % 100:02}"
