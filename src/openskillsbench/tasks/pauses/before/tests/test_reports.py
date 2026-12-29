import csv
import io
import unittest
from datetime import date

from billing import accounts, cancellations, comments, exports, members, privacy
from billing.errors import Conflict
from billing.members import Role
from billing.reports import churn, debts, recurring, takings
from tests.world import BAD_CARD, World


class ReportsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.world = World("2026-03-10T12:00")
        self.yearly = self.world.open("Alps", currency="EUR", region="DE")
        self.monthly = self.world.open("Fjord")
        self.world.subscribe(self.yearly, "team-yearly", 2)
        self.leaving = self.world.subscribe(self.monthly, "business", 3)

    def test_recurring_revenue_looks_back_in_time(self) -> None:
        self.world.pass_days(5)
        cancellations.cancel_now(self.world.ctx, self.leaving, "test")
        report = recurring.on(self.world.ctx, date(2026, 3, 14))
        self.assertEqual(report, {"EUR": 4000, "USD": 18000})
        self.assertEqual(recurring.on(self.world.ctx, date(2026, 3, 15)), {"EUR": 4000})

    def test_churn(self) -> None:
        self.world.pass_days(30)
        cancellations.cancel_now(self.world.ctx, self.world.get(self.leaving), "test")
        self.assertEqual(churn.in_month(self.world.ctx, date(2026, 3, 1)).at_start, 0)
        april = churn.in_month(self.world.ctx, date(2026, 4, 1))
        self.assertEqual((april.at_start, april.lost, april.percent), (2, 1, 50.0))

    def test_takings(self) -> None:
        self.world.pass_days(31)
        march = takings.in_month(self.world.ctx, date(2026, 3, 1))
        self.assertEqual(march["EUR"], {"paid": 57120, "tax": 9120, "invoices": 1})
        self.assertEqual(march["USD"]["paid"], 18000)

    def test_debts(self) -> None:
        accounts.change_card(self.world.ctx, self.monthly.id, BAD_CARD, "test")
        self.world.pass_days(40)
        self.assertEqual(debts.by_age(self.world.ctx)["USD"]["up to 14 days"], 18000)


class ExportsTest(unittest.TestCase):
    def test_subscriptions(self) -> None:
        world = World()
        world.subscribe(world.open("=Sum Hikes", currency="JPY", region="JP"), "team-yearly", 2)
        (row,) = csv.DictReader(io.StringIO(exports.subscriptions_file(world.ctx)))
        self.assertEqual((row["Name"], row["Status"]), ("'=Sum Hikes", "Paying"))
        self.assertEqual((row["Monthly"], row["Period ends"]), ("6800", "2027-03-02"))

    def test_invoices(self) -> None:
        world = World()
        world.subscribe(world.open())
        world.pass_days(31)
        (row,) = csv.DictReader(io.StringIO(exports.invoices_file(world.ctx, date(2026, 4, 1))))
        self.assertEqual((row["Issued"], row["Total"]), ("2026-04-02", "60.00"))


class PrivacyTest(unittest.TestCase):
    def test_nothing_personal_is_left(self) -> None:
        world = World()
        account = world.open("Mara Lind")
        for name in ("mara", "lars"):
            address = f"{name}@lind.example"
            members.invite(world.ctx, account.id, address, Role.OWNER, "test")
        comments.add(world.ctx, account.id, "Ines", "Mara called about her invoice.")
        with self.assertRaises(Conflict):
            privacy.erase(world.ctx, account.id, "test")
        accounts.close(world.ctx, account.id, "test")
        privacy.erase(world.ctx, account.id, "test")
        left = str(privacy.collect(world.ctx, account.id)).lower()
        self.assertNotIn("mara", left)
        self.assertNotIn("lind", left)
