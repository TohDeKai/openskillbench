from dataclasses import dataclass

CENTS_PER_POINT = 100
SECONDS_PER_DAY = 24 * 60 * 60
DAYS = 365


@dataclass(frozen=True)
class Entry:
    points: int
    paid_at: float

    def counts(self, now):
        return now < self.paid_at + DAYS * SECONDS_PER_DAY


def points_for(cents):
    return cents // CENTS_PER_POINT
