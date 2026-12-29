from enum import StrEnum


class Status(StrEnum):
    TRIAL = "trial"
    ACTIVE = "active"
    PAST_DUE = "past_due"
    PAUSED = "paused"
    CANCELLED = "cancelled"


# An account has at most one subscription in one of these.
LIVE = (Status.TRIAL, Status.ACTIVE, Status.PAST_DUE, Status.PAUSED)
