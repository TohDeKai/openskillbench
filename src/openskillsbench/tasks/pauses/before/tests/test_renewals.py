import unittest
from datetime import date

from billing import accounts, invoices, usage
from billing.states import Status
from tests.world import BAD_CARD, GOOD_CARD, World


class RenewalTest(unittest.TestCase):
    def test_the_same_day_each_month(self) -> None:
        world = World("2026-01-31T12:00")
        subscription = world.subscribe(world.open())
        ends = [subscription.period_end]
        for _ in range(3):
            world.pass_days((ends[-1] - world.clock.now().date()).days)
            ends.append(world.get(subscription).period_end)
        self.assertEqual(
            ends, [date(2026, 2, 28), date(2026, 3, 31), date(2026, 4, 30), date(2026, 5, 31)]
        )
        self.assertEqual(world.gateway.taken(), 4 * 6000)

    def test_it_starts_when_the_day_starts_for_the_customer(self) -> None:
        world = World("2026-04-01T12:00")
        ahead = world.subscribe(world.open("Early", zone="Pacific/Auckland"))
        behind = world.subscribe(world.open("Late", zone="Pacific/Honolulu"))
        self.assertEqual(ahead.period_end, date(2026, 5, 2))
        world.pass_days(29)
        world.clock.move(hours=13)
        world.pass_days(0)
        self.assertEqual(world.get(behind).period_end, date(2026, 5, 1))
        world.pass_days(1)
        self.assertEqual(world.get(ahead).period_end, date(2026, 6, 2))
        self.assertEqual(world.get(behind).period_end, date(2026, 6, 1))

    def test_a_reminder_comes_once(self) -> None:
        world = World()
        world.subscribe(world.open())
        world.pass_days(30)
        self.assertEqual(world.mailer.subjects().count("Your subscription renews soon"), 1)

    def test_extra_uploads_are_on_the_next_invoice(self) -> None:
        world = World()
        account = world.open()
        subscription = world.subscribe(account)
        for reference in ("a", "b", "b"):
            usage.record(
                world.ctx, subscription.id, Status.ACTIVE, 5101, date(2026, 3, 3), reference
            )
        world.pass_days(31)
        latest = invoices.of_account(world.ctx, account.id)[0]
        self.assertEqual(latest.total, 6000 + 3 * 100)
        self.assertEqual(usage.not_billed(world.ctx, subscription.id), 0)


class DunningTest(unittest.TestCase):
    def setUp(self) -> None:
        self.world = World("2026-04-01T12:00")
        self.account = self.world.open()
        self.subscription = self.world.subscribe(self.account)
        accounts.change_card(self.world.ctx, self.account.id, BAD_CARD, "test")
        self.world.pass_days(30)

    def test_a_late_payment(self) -> None:
        self.assertEqual(self.world.get(self.subscription).status, Status.PAST_DUE)
        accounts.change_card(self.world.ctx, self.account.id, GOOD_CARD, "test")
        self.world.pass_days(3)
        self.assertEqual(self.world.get(self.subscription).status, Status.ACTIVE)
        self.assertEqual(self.world.gateway.taken(), 12000)

    def test_no_payment_ends_the_subscription(self) -> None:
        self.world.pass_days(11)
        self.assertEqual(self.world.get(self.subscription).status, Status.PAST_DUE)
        self.world.pass_days(1)
        self.assertEqual(self.world.get(self.subscription).status, Status.CANCELLED)
        self.assertEqual(invoices.unpaid(self.world.ctx, self.subscription.id), [])
        failed = self.world.mailer.subjects().count("We could not charge your card")
        self.assertEqual(failed, 3)
