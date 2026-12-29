"""What happened, told to the parts of the service that asked to hear about it."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from billing.context import Context
from billing.db import insert


@dataclass(frozen=True)
class Event:
    id: int
    name: str
    account_id: int
    data: dict[str, Any]


Listener = Callable[[Context, Event], None]

_listeners: list[Listener] = []


def listen(listener: Listener) -> Listener:
    _listeners.append(listener)
    return listener


def publish(ctx: Context, name: str, account_id: int, **data: Any) -> None:
    event_id = insert(
        ctx.db,
        "events",
        name=name,
        account_id=account_id,
        data=data,
        happened_at=ctx.clock.now(),
    )
    for listener in _listeners:
        listener(ctx, Event(event_id, name, account_id, data))
