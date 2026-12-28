from dataclasses import dataclass
from datetime import date, timedelta

from billing import dates, history, subscriptions
from billing.context import Context
from billing.states import Status

_CUSTOMERS = (Status.ACTIVE, Status.PAST_DUE)


@dataclass(frozen=True)
class Churn:
    at_start: int
    lost: int

    @property
    def percent(self) -> float:
        return round(100 * self.lost / self.at_start, 1) if self.at_start else 0.0


def in_month(ctx: Context, month: date) -> Churn:
    """How many of the paying customers at the start of a month were gone at the end."""
    first, after = dates.month_of(month)
    eve, last = first - timedelta(days=1), after - timedelta(days=1)
    at_start = [
        subscription.id
        for subscription in subscriptions.everything(ctx)
        if history.status_on(ctx, subscription.id, eve) in _CUSTOMERS
    ]
    lost = [it for it in at_start if history.status_on(ctx, it, last) is Status.CANCELLED]
    return Churn(len(at_start), len(lost))
