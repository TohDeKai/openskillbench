from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class _Bucket:
    left: float
    seen_at: float


class Limiter:
    """Lets each caller send a burst of requests, and then a steady number each second."""

    def __init__(self, per_second: float, burst: int, time: Callable[[], float]) -> None:
        self._per_second = per_second
        self._burst = burst
        self._time = time
        self._buckets: dict[str, _Bucket] = {}

    def allows(self, caller: str) -> bool:
        now = self._time()
        last = self._buckets.get(caller, _Bucket(self._burst, now))
        left = min(self._burst, last.left + (now - last.seen_at) * self._per_second)
        is_allowed = left >= 1
        self._buckets[caller] = _Bucket(left - 1 if is_allowed else left, now)
        return is_allowed

    def forget_idle(self) -> None:
        """Drop callers that are back at a full burst, so that the list does not grow."""
        now = self._time()
        full = self._burst / self._per_second
        self._buckets = {
            caller: bucket
            for caller, bucket in self._buckets.items()
            if now - bucket.seen_at < full
        }
