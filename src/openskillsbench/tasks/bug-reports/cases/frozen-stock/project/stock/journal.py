import threading
from dataclasses import dataclass


@dataclass(frozen=True)
class Line:
    item: str
    warehouse: str
    change: int


class Journal:
    """Everything that ever changed a count, in order."""

    def __init__(self, save):
        self.lock = threading.RLock()
        self._save = save
        self._lines = []

    def write(self, line):
        with self.lock:
            self._save(line)
            self._lines.append(line)

    def lines(self):
        with self.lock:
            return tuple(self._lines)
