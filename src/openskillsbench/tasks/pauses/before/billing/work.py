import logging
from collections.abc import Callable, Iterable
from typing import Any, TypeVar

from billing.context import Context
from billing.db import transaction

log = logging.getLogger("billing")

Item = TypeVar("Item")


def each(ctx: Context, items: Iterable[Item], do: Callable[[Context, Item], Any]) -> int:
    """Do a piece of work for each item, and return for how many it succeeded.

    An item that fails is logged and left for the next run. It does not hold up the rest.
    """
    done = 0
    for item in items:
        try:
            with transaction(ctx.db):
                do(ctx, item)
            done += 1
        except Exception:
            log.exception("Could not finish %r", item)
    return done
