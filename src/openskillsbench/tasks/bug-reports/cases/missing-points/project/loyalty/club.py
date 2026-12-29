import logging
from collections import defaultdict

from loyalty.points import Entry, points_for
from loyalty.reader import PAID, REFUNDED, read

log = logging.getLogger(__name__)


class Club:
    def __init__(self):
        self._entries = defaultdict(list)
        self._seen = set()

    def handle(self, message):
        event = read(message)
        if event.get("type") not in (PAID, REFUNDED):
            return  # The queue has messages for others, too.
        if event.get("event_id") in self._seen:
            log.debug("message %s came again", event.get("event_id"))
            return
        self._seen.add(event.get("event_id"))
        member = event.get("member_id")
        if member is None:
            return  # A guest.
        points = points_for(event.get("total_cents", 0))
        if event["type"] == REFUNDED:
            points = -points
        self._entries[member].append(Entry(points, event.get("paid_at")))

    def balance(self, member, now):
        entries = self._entries.get(member, ())
        return sum(entry.points for entry in entries if entry.counts(now))

    def members(self):
        return sorted(self._entries)
