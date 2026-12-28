"""Work that nobody asks for. Cron starts it every hour, because days start at different hours."""

import logging
from collections.abc import Callable

from billing import (
    cancellations,
    dunning,
    notices,
    pauses,
    reminders,
    renewals,
    trials,
    webhooks,
)
from billing.context import Context

log = logging.getLogger("billing")

HOURLY: tuple[tuple[str, Callable[[Context], int]], ...] = (
    ("cancellations", cancellations.apply_due),
    ("trials", trials.end_due),
    ("pauses", pauses.resume_due),
    ("renewals", renewals.renew_due),
    ("retries", dunning.retry_due),
    ("reminders", reminders.queue_due),
    ("emails", notices.send_due),
    ("webhooks", webhooks.deliver_due),
)


def run_hourly(ctx: Context) -> dict[str, int]:
    """Run every job, and return how much each one did."""
    done = {}
    for name, job in HOURLY:
        try:
            done[name] = job(ctx)
        except Exception:
            log.exception("The job %s stopped", name)
    return done
