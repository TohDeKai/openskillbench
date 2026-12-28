"""The shop's calendar. The shop counts its days in its own time zone, not in UTC."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

SHOP_ZONE = timezone(timedelta(hours=8))


def shop_day(at: datetime) -> date:
    return at.astimezone(SHOP_ZONE).date()


def is_between(at: datetime, first: date, last: date) -> bool:
    """Whether a moment is on one of the days from `first` to `last`, both included."""
    return first <= shop_day(at) <= last


def month_days(year: int, month: int) -> tuple[date, date]:
    """The first and the last day of a month."""
    next_month = date(year + month // 12, month % 12 + 1, 1)
    return date(year, month, 1), next_month - timedelta(days=1)
