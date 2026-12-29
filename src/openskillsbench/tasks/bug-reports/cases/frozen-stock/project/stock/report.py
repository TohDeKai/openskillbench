from dataclasses import dataclass

from stock.journal import Line


@dataclass(frozen=True)
class Report:
    lines: tuple[Line, ...]
    counts: dict[str, dict[str, int]]


def month_report(service, journal):
    """Everything that changed, and what is in every warehouse now."""
    # Nothing may be written in between, or the lines and the counts would not belong together.
    with journal.lock:
        return Report(journal.lines(), service.counts())
