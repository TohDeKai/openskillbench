import csv
import hashlib
import threading
import time
import tracemalloc
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from export import export_sales
from export.database import connect

MB = 1024 * 1024
ALLOWED = 5 * MB
INSERT = "INSERT INTO sales VALUES (?, ?, ?, ?, ?, ?)"


def sale(number):
    day = f"2026-{number * 7 % 12 + 1:02}-{number * 11 % 28 + 1:02}"
    shop = ("Porto", "Lisbon", "Faro")[number % 3]
    return (number, day, shop, f"Chair, oak, model {number % 977}, dark green", 1, 100 + number % 7)


class ExportCheck(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.database = str(Path(folder.name, "sales.db"))
        self.accounting = Path(folder.name, "accounting")
        self.accounting.mkdir()
        self.target = self.accounting / "sales.csv"

    def fill(self, count, *more):
        with closing(connect(self.database)) as connection:
            connection.executemany(INSERT, (sale(number) for number in range(1, count + 1)))
            connection.executemany(INSERT, more)
            connection.commit()

    def check_file(self, summary):
        """The first line, the order and the summary must all fit the lines. Gives their number."""
        digest = hashlib.sha256()
        with self.target.open("rb") as file:
            while part := file.read(MB):
                digest.update(part)
        self.assertEqual(summary.sha256, digest.hexdigest())
        with self.target.open(encoding="utf-8", newline="") as file:
            first = file.readline()
            rows = csv.reader(file)
            self.assertEqual(next(rows), ["day", "id", "shop", "item", "pieces", "cents"])
            count = cents = 0
            before = ("", 0)
            for day, number, *_, price in rows:
                self.assertLess(before, (day, int(number)))
                before = (day, int(number))
                count += 1
                cents += int(price)
        self.assertEqual(first, f"# sales={count} cents={cents}\n")
        self.assertEqual((summary.sales, summary.cents), (count, cents))
        return count

    def test_many_sales_need_little_memory(self):
        """150,000 sales need no more than 5 MB of memory."""
        self.fill(150_000)
        tracemalloc.start()
        summary = export_sales(self.database, self.target)
        _, most = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        self.assertEqual(self.check_file(summary), 150_000)
        self.assertLess(most, ALLOWED, f"It used {most / MB:.0f} MB.")

    def test_a_problem_in_the_middle(self):
        """If a sale cannot be exported, the file of the night before stays, and nothing else."""
        self.fill(5_000, (9_999, "2026-12-31", "Porto", "Lamp", 1, "unknown"))
        self.target.write_text("yesterday")

        with self.assertRaises(Exception):
            export_sales(self.database, self.target)

        self.assertEqual(self.target.read_text(), "yesterday")
        self.assertEqual([path.name for path in self.accounting.iterdir()], ["sales.csv"])

    def test_the_file_is_complete_from_its_first_moment(self):
        """Whoever looks at the file during the export sees a complete one."""
        self.fill(40_000)
        self.target.write_text("yesterday")
        sizes, is_over = set(), threading.Event()

        def look():
            while not is_over.is_set():
                sizes.add(self.target.stat().st_size if self.target.exists() else -1)
                time.sleep(0.0005)

        watcher = threading.Thread(target=look, daemon=True)
        watcher.start()
        summary = export_sales(self.database, self.target)
        is_over.set()
        watcher.join(5)

        self.assertEqual(self.check_file(summary), 40_000)
        self.assertLessEqual(sizes, {len("yesterday"), self.target.stat().st_size})
        self.assertEqual([path.name for path in self.accounting.iterdir()], ["sales.csv"])

    def test_whoever_reads_the_old_file(self):
        """Whoever is reading the file of the night before can finish reading it."""
        self.fill(2_000)
        self.target.write_text("yesterday")

        with self.target.open() as old:
            export_sales(self.database, self.target)
            self.assertEqual(old.read(), "yesterday")

    def test_sales_during_the_export(self):
        """The first line fits the lines below it, also while the shops keep selling."""
        self.fill(40_000)
        is_over, sold = threading.Event(), []

        def sell():
            with closing(connect(self.database)) as connection:
                while not is_over.is_set():
                    number = 100_000 + len(sold)
                    connection.execute(INSERT, sale(number))
                    connection.commit()
                    sold.append(number)

        shop = threading.Thread(target=sell, daemon=True)
        shop.start()
        for _ in range(4):
            before = len(sold)
            summary = export_sales(self.database, self.target)
            during = len(sold) - before
            self.assertGreaterEqual(self.check_file(summary), 40_000 + before)
            self.assertGreater(during, 0, "The shops could not sell during the export.")
        is_over.set()
        shop.join(5)

    def test_an_ordinary_night(self):
        """The file looks as before."""
        self.fill(0, (7, "2026-03-02", "Évora", 'Lamp "Sol", big', 2, 9980), sale(3))
        self.check_file(export_sales(str(self.database), str(self.target)))

        lines = self.target.read_text(encoding="utf-8").splitlines()
        self.assertIn('2026-03-02,7,Évora,"Lamp ""Sol"", big",2,9980', lines)
