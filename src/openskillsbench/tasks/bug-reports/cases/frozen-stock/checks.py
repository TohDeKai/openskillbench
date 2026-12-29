import threading
import time
import unittest

from stock import Journal, NotEnough, StockService, month_report

SOON = 4


def added_up(lines):
    counts = {}
    for line in lines:
        key = (line.warehouse, line.item)
        counts[key] = counts.get(key, 0) + line.change
    return {key: pieces for key, pieces in counts.items() if pieces}


def flat(counts):
    return {(name, item): n for name, pieces in counts.items() for item, n in pieces.items() if n}


class StockCheck(unittest.TestCase):
    def setUp(self):
        self.journal = Journal(lambda line: time.sleep(0.003))
        self.service = StockService(["Porto", "Lisbon", "Faro"], self.journal)
        for warehouse in ("Porto", "Lisbon", "Faro"):
            self.service.receive(warehouse, "lamp", 100)

    def at_once(self, *jobs, times=12):
        """Do each job several times in a thread of its own. All start together, and all must end."""
        start, problems = threading.Barrier(len(jobs)), []

        def work(job):
            start.wait(SOON)
            try:
                for _ in range(times):
                    job()
            except Exception as error:
                problems.append(f"{type(error).__name__}: {error}")

        threads = [threading.Thread(target=work, args=(job,), daemon=True) for job in jobs]
        for thread in threads:
            thread.start()
        end = time.monotonic() + SOON
        for thread in threads:
            thread.join(max(0.0, end - time.monotonic()))
        self.assertFalse(any(it.is_alive() for it in threads), "It froze.")
        self.assertEqual(problems, [])

    def mover(self, source, target, pieces=1):
        return lambda: self.service.move("lamp", source, target, pieces)

    def test_moves_in_both_directions(self):
        """People who send things to each other at the same time do not freeze it."""
        self.at_once(self.mover("Porto", "Lisbon"), self.mover("Lisbon", "Porto", 2))

        self.assertEqual(self.service.count("Porto", "lamp"), 112)
        self.assertEqual(self.service.count("Lisbon", "lamp"), 88)

    def test_moves_in_a_circle(self):
        """Moves between three warehouses at the same time do not freeze it."""
        self.at_once(
            self.mover("Porto", "Lisbon"),
            self.mover("Lisbon", "Faro"),
            self.mover("Faro", "Porto"),
            self.mover("Faro", "Lisbon"),
        )

        self.assertEqual(self.service.totals(), {"lamp": 300})
        self.assertEqual(self.service.count("Lisbon", "lamp"), 112)

    def test_the_month_report_during_moves(self):
        """A month report during moves does not freeze it, and its counts match its lines."""
        reports = []
        self.at_once(
            lambda: reports.append(month_report(self.service, self.journal)),
            self.mover("Porto", "Lisbon"),
            self.mover("Lisbon", "Faro"),
        )

        for report in reports:
            self.assertEqual(flat(report.counts), added_up(report.lines))
            self.assertEqual(sum(added_up(report.lines).values()), 300)

    def test_totals_during_moves(self):
        """The totals during moves do not freeze it, and miss no piece that is being moved."""
        seen = []
        self.at_once(
            lambda: seen.append(self.service.totals()),
            lambda: seen.append(self.service.totals()),
            self.mover("Porto", "Lisbon"),
            self.mover("Lisbon", "Porto"),
            self.mover("Faro", "Porto"),
        )

        self.assertEqual([total for total in seen if total != {"lamp": 300}], [])

    def test_a_move_to_the_same_warehouse(self):
        """Moving something to where it already is freezes nothing and changes no count."""
        self.at_once(self.mover("Porto", "Porto", 5), times=1)

        self.assertEqual(self.service.count("Porto", "lamp"), 100)
        report = month_report(self.service, self.journal)
        self.assertEqual(flat(report.counts), added_up(report.lines))

    def test_a_move_that_fails_leaves_nothing_behind(self):
        """A move without enough pieces changes nothing, and the next move works."""

        def too_many():
            with self.assertRaises(NotEnough):
                self.service.move("lamp", "Porto", "Lisbon", 101)

        self.at_once(too_many, times=2)
        self.assertEqual(len(self.journal.lines()), 3)
        self.at_once(self.mover("Porto", "Lisbon"), self.mover("Lisbon", "Porto"), times=2)

        self.assertEqual(self.service.totals(), {"lamp": 300})

    def test_the_journal_misses_nothing(self):
        """After many moves at the same time, the journal adds up to the counts."""
        self.at_once(
            self.mover("Porto", "Lisbon", 3),
            self.mover("Lisbon", "Porto"),
            lambda: self.service.receive("Faro", "chair", 2),
        )

        self.assertEqual(flat(self.service.counts()), added_up(self.journal.lines()))
        self.assertEqual(self.service.count("Faro", "chair"), 24)
