import unittest
from datetime import date

from billing import cancellations, changes, credits, invoices, members
from billing.errors import CardDeclined, Conflict
from billing.members import Role
from billing.states import Status
from tests.world import BAD_CARD, World


class SeatsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.world = World("2026-04-01T12:00")
        self.account = self.world.open()
        self.subscription = self.world.subscribe(self.account, "business", 2)

    def test_more_seats_cost_the_rest_of_the_period(self) -> None:
        self.world.pass_days(10)
        changed = changes.change_seats(self.world.ctx, self.world.get(self.subscription), 5, "test")
        self.assertEqual(changed.seats, 5)
        latest = invoices.of_account(self.world.ctx, self.account.id)[0]
        self.assertEqual(latest.total, 3 * 6000 * 20 // 30)

    def test_fewer_seats_wait_for_the_renewal(self) -> None:
        changed = changes.change_seats(self.world.ctx, self.subscription, 1, "test")
        self.assertEqual((changed.seats, changed.next_seats), (2, 1))
        self.world.pass_days(30)
        renewed = self.world.get(self.subscription)
        self.assertEqual((renewed.seats, renewed.next_seats), (1, None))
        self.assertEqual(self.world.gateway.taken(), 12000 + 6000)

    def test_seats_in_use_stay(self) -> None:
        for name in ("ana", "bo"):
            member = members.invite(
                self.world.ctx, self.account.id, f"{name}@example.com", Role.MEMBER, "test"
            )
            members.give_seat(self.world.ctx, self.account.id, member.id, "test")
        with self.assertRaises(Conflict):
            changes.change_seats(self.world.ctx, self.subscription, 1, "test")

    def test_a_declined_card(self) -> None:
        self.world.ask(f"PUT /accounts/{self.account.id}/card", card=BAD_CARD)
        with self.assertRaises(CardDeclined):
            changes.change_seats(self.world.ctx, self.subscription, 5, "test")


class PlanTest(unittest.TestCase):
    def setUp(self) -> None:
        self.world = World("2026-04-01T12:00")
        self.account = self.world.open()

    def test_days_left_pay_for_the_new_plan(self) -> None:
        subscription = self.world.subscribe(self.account, "business")
        self.world.pass_days(15)
        changed = changes.change_plan(self.world.ctx, subscription, "business-yearly", "test")
        self.assertEqual(changed.period_end, date(2027, 4, 16))
        latest = invoices.of_account(self.world.ctx, self.account.id)[0]
        self.assertEqual((latest.credit, latest.total), (3000, 64800 - 3000))

    def test_not_while_it_is_about_to_end(self) -> None:
        subscription = self.world.subscribe(self.account, "business")
        ending = cancellations.cancel_at_end(self.world.ctx, subscription, "test")
        with self.assertRaises(Conflict):
            changes.change_plan(self.world.ctx, ending, "team", "test")


class CancelTest(unittest.TestCase):
    def setUp(self) -> None:
        self.world = World("2026-04-01T12:00")
        self.account = self.world.open(region="GB", currency="GBP")
        self.subscription = self.world.subscribe(self.account, "business")

    def test_at_the_end_of_the_period(self) -> None:
        cancellations.cancel_at_end(self.world.ctx, self.subscription, "test")
        self.world.pass_days(29)
        self.assertEqual(self.world.get(self.subscription).status, Status.ACTIVE)
        self.world.pass_days(1)
        self.assertEqual(self.world.get(self.subscription).status, Status.CANCELLED)
        self.assertEqual(self.world.gateway.taken("GBP"), 6000)

    def test_a_change_of_mind(self) -> None:
        ending = cancellations.cancel_at_end(self.world.ctx, self.subscription, "test")
        cancellations.keep(self.world.ctx, ending, "test")
        self.world.pass_days(31)
        self.assertEqual(self.world.get(self.subscription).status, Status.ACTIVE)

    def test_right_away_gives_credit_with_the_tax(self) -> None:
        self.world.pass_days(10)
        cancellations.cancel_now(self.world.ctx, self.subscription, "test")
        self.assertEqual(credits.balance(self.world.ctx, self.account.id), 6000 * 20 // 30)
        self.assertIn("Your subscription has ended", self._queued())

    def _queued(self) -> list[str]:
        rows = self.world.ctx.db.execute("SELECT subject FROM notices WHERE sent_at IS NULL")
        return [row["subject"] for row in rows]
