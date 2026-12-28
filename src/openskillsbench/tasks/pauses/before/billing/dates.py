from calendar import monthrange
from datetime import date


def add_months(day: date, months: int, billing_day: int | None = None) -> date:
    """Move a date by whole months. In a month that is too short, it is the last day.

    `billing_day` is the day of the month to aim for, when that is not the day of `day`.
    """
    count = day.year * 12 + day.month - 1 + months
    year, month = count // 12, count % 12 + 1
    return date(year, month, min(billing_day or day.day, monthrange(year, month)[1]))


def month_of(day: date) -> tuple[date, date]:
    """The first day of the month a date is in, and the first day of the next month."""
    first = day.replace(day=1)
    return first, add_months(first, 1)


def parse(text: str | None) -> date | None:
    return date.fromisoformat(text) if text else None


def show(day: date) -> str:
    return f"{day.day} {day:%B %Y}"
