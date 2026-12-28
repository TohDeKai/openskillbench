import unittest
from datetime import UTC, date, datetime

from billing import dates, money, schema, tax
from billing.db import connect, insert, transaction
from tests.world import StoppedClock


class DatesTest(unittest.TestCase):
    def test_a_month_later(self) -> None:
        self.assertEqual(dates.add_months(date(2026, 3, 14), 1), date(2026, 4, 14))
        self.assertEqual(dates.add_months(date(2026, 11, 14), 3), date(2027, 2, 14))

    def test_a_short_month(self) -> None:
        self.assertEqual(dates.add_months(date(2026, 1, 31), 1), date(2026, 2, 28))
        self.assertEqual(dates.add_months(date(2026, 2, 28), 1, 31), date(2026, 3, 31))

    def test_the_month_of_a_date(self) -> None:
        self.assertEqual(dates.month_of(date(2026, 12, 9)), (date(2026, 12, 1), date(2027, 1, 1)))

    def test_today_depends_on_where_you_are(self) -> None:
        clock = StoppedClock(datetime(2026, 3, 2, 22, tzinfo=UTC))
        self.assertEqual(clock.today("America/Denver"), date(2026, 3, 2))
        self.assertEqual(clock.today("Pacific/Auckland"), date(2026, 3, 3))
        self.assertEqual(clock.latest_today(), date(2026, 3, 3))


class MoneyTest(unittest.TestCase):
    def test_showing_amounts(self) -> None:
        self.assertEqual(money.show(123456, "USD"), "$1,234.56")
        self.assertEqual(money.show(1800, "JPY"), "¥1,800")
        self.assertEqual(money.show(-5, "EUR"), "-€0.05")
        self.assertEqual(money.plain(123456, "GBP"), "1234.56")

    def test_a_portion_is_rounded(self) -> None:
        self.assertEqual(money.portion(999, 1000), 100)
        self.assertEqual(money.portion(994, 1000), 99)

    def test_tax_depends_on_the_region(self) -> None:
        self.assertEqual(tax.on(1000, "DE"), 190)
        self.assertEqual(tax.on(1000, "US"), 0)


class DatabaseTest(unittest.TestCase):
    def test_migrating_twice_changes_nothing(self) -> None:
        db = connect()
        schema.migrate(db)
        version = db.execute("PRAGMA user_version").fetchone()[0]
        self.assertEqual(version, len(schema.MIGRATIONS))

    def test_a_failed_transaction_leaves_nothing(self) -> None:
        db = connect()
        with transaction(db):
            insert(db, "coupons", code="KEEP", discount=100, periods=1)
            with self.assertRaises(ZeroDivisionError), transaction(db):
                insert(db, "coupons", code="LOSE", discount=100, periods=1)
                raise ZeroDivisionError
        codes = [row["code"] for row in db.execute("SELECT code FROM coupons")]
        self.assertEqual(codes, ["KEEP"])
