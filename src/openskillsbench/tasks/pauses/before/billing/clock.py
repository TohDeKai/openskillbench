from datetime import UTC, date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

_FIRST_ZONE = timezone(timedelta(hours=14))


class Clock:
    def now(self) -> datetime:
        return datetime.now(UTC).replace(microsecond=0)

    def today(self, zone: str) -> date:
        """The date on the wall in a time zone such as `Europe/Lisbon`."""
        return self.now().astimezone(ZoneInfo(zone)).date()

    def latest_today(self) -> date:
        """The date where the day starts first. No customer is further ahead than this."""
        return self.now().astimezone(_FIRST_ZONE).date()
