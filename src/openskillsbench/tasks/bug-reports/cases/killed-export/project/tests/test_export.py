import hashlib
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from export import export_sales
from export.database import connect
from export.lines import BadSale

EXPECTED = """\
# sales=3 cents=18880
day,id,shop,item,pieces,cents
2026-03-01,2,Porto,Floor lamp,1,4990
2026-03-02,1,Lisbon,"Chair, oak",1,8900
2026-03-02,3,Porto,Floor lamp,1,4990
"""


class ExportTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.database = str(Path(folder.name, "sales.db"))
        self.target = Path(folder.name, "sales.csv")

    def add(self, *sales):
        with closing(connect(self.database)) as connection:
            connection.executemany("INSERT INTO sales VALUES (?, ?, ?, ?, ?, ?)", sales)
            connection.commit()

    def test_the_file_and_its_summary(self):
        self.add(
            (1, "2026-03-02", "Lisbon", "Chair, oak", 1, 8900),
            (2, "2026-03-01", "Porto", "Floor lamp", 1, 4990),
            (3, "2026-03-02", "Porto", "Floor lamp", 1, 4990),
        )

        summary = export_sales(self.database, self.target)

        self.assertEqual(self.target.read_text(), EXPECTED)
        self.assertEqual((summary.sales, summary.cents), (3, 18880))
        self.assertEqual(summary.sha256, hashlib.sha256(EXPECTED.encode()).hexdigest())

    def test_a_sale_without_an_amount_stops_the_export(self):
        self.target.write_text("yesterday")
        self.add((1, "2026-03-02", "Lisbon", "Chair", 1, "unknown"))

        with self.assertRaises(BadSale):
            export_sales(self.database, self.target)
        self.assertEqual(self.target.read_text(), "yesterday")

    def test_no_sales(self):
        export_sales(self.database, self.target)

        self.assertEqual(self.target.read_text().splitlines()[0], "# sales=0 cents=0")


if __name__ == "__main__":
    unittest.main()
