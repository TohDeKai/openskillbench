import unittest

from stock import Journal, Line, NotEnough, StockService, UnknownWarehouse, month_report


class StockTest(unittest.TestCase):
    def setUp(self):
        self.saved = []
        self.journal = Journal(self.saved.append)
        self.service = StockService(["Porto", "Lisbon", "Faro"], self.journal)
        self.service.receive("Porto", "lamp", 10)

    def test_a_move_changes_both_warehouses(self):
        self.service.move("lamp", "Porto", "Lisbon", 3)

        self.assertEqual(self.service.count("Porto", "lamp"), 7)
        self.assertEqual(self.service.count("Lisbon", "lamp"), 3)
        self.assertEqual(self.service.totals(), {"lamp": 10})

    def test_nothing_moves_when_there_is_not_enough(self):
        with self.assertRaises(NotEnough):
            self.service.move("lamp", "Porto", "Lisbon", 11)

        self.assertEqual(self.service.counts(), {"Porto": {"lamp": 10}, "Lisbon": {}, "Faro": {}})
        self.assertEqual(self.saved, [Line("lamp", "Porto", 10)])

    def test_every_change_is_in_the_journal(self):
        self.service.move("lamp", "Porto", "Faro", 4)

        changes = {(line.warehouse, line.change) for line in self.saved}
        self.assertEqual(changes, {("Porto", 10), ("Porto", -4), ("Faro", 4)})

    def test_the_month_report_has_the_lines_and_the_counts(self):
        self.service.move("lamp", "Porto", "Faro", 4)

        report = month_report(self.service, self.journal)

        self.assertEqual(len(report.lines), 3)
        self.assertEqual(report.counts["Faro"], {"lamp": 4})

    def test_a_warehouse_must_exist(self):
        with self.assertRaises(UnknownWarehouse):
            self.service.move("lamp", "Porto", "Paris", 1)


if __name__ == "__main__":
    unittest.main()
