from datetime import datetime


def month_in(zone, year, month):
    """When a month begins in this time zone, and when the next one does."""
    start = datetime(year, month, 1, tzinfo=zone)
    end = datetime(year + month // 12, month % 12 + 1, 1, tzinfo=zone)
    return start, end


def shown_in(zone, moment):
    return datetime.fromisoformat(moment).astimezone(zone).strftime("%Y-%m-%d %H:%M")
