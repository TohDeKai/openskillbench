import unittest
from datetime import date

from billing import accounts, coupons, invoices, trials
from billing.errors import CardDeclined, Conflict, Invalid
from billing.states import Status
from tests.world import BAD_CARD, GOOD_CARD, World


class SignupTest(unittest.TestCase):
    def setUp(self) -> None:
        self.world = World()

    def test_a_plan_without_a_trial_is_charged_at_once(self) -> None:
        account = self.world.open(region="DE", currency="EUR")
        subscription = self.world.subscribe(account, "business", 3)
        self.assertEqual(subscription.status, Status.ACTIVE)
        self.assertEqual(subscription.period_end, date(2026, 4, 2))
        (invoice,) = invoices.of_account(self.world.ctx, account.id)
        self.assertEqual((invoice.subtotal, invoice.tax, invoice.total), (16500, 3135, 19635))
        self.assertEqual(self.world.gateway.taken("EUR"), 19635)

    def test_a_declined_card_starts_nothing(self) -> None:
        with self.assertRaises(CardDeclined):
            self.world.subscribe(self.world.open(card=BAD_CARD))

    def test_one_subscription_at_a_time(self) -> None:
        account = self.world.open()
        self.world.subscribe(account)
        with self.assertRaises(Conflict):
            self.world.subscribe(account, "team")

    def test_a_coupon_lasts_for_some_periods(self) -> None:
        coupons.create(self.world.ctx, "spring", 2000, 2, date(2026, 3, 31))
        subscription = self.world.subscribe(self.world.open(), coupon="Spring")
        self.world.pass_days(70)
        totals = [it.total for it in invoices.of_account(self.world.ctx, subscription.account_id)]
        self.assertEqual(totals, [6000, 4800, 4800])

    def test_a_coupon_that_is_over(self) -> None:
        coupons.create(self.world.ctx, "winter", 2000, 2, date(2026, 2, 28))
        with self.assertRaises(Invalid):
            self.world.subscribe(self.world.open(), coupon="winter")


class TrialTest(unittest.TestCase):
    def setUp(self) -> None:
        self.world = World()

    def test_a_trial_is_free_and_then_paid(self) -> None:
        subscription = self.world.subscribe(self.world.open(), "team", 2)
        self.assertEqual(subscription.status, Status.TRIAL)
        self.world.pass_days(13)
        self.assertEqual(self.world.gateway.taken(), 0)
        self.assertIn("Your free trial ends soon", self.world.mailer.subjects())
        self.world.pass_days(1)
        self.assertEqual(self.world.gateway.taken(), 5000)
        self.assertEqual(self.world.get(subscription).period_end, date(2026, 4, 16))

    def test_a_trial_without_a_card_ends(self) -> None:
        subscription = self.world.subscribe(self.world.open(card=""), "team")
        self.world.pass_days(14)
        self.assertEqual(self.world.get(subscription).status, Status.CANCELLED)

    def test_only_the_first_subscription_has_a_trial(self) -> None:
        account = self.world.open(card="")
        self.world.subscribe(account, "team")
        self.world.pass_days(14)
        accounts.change_card(self.world.ctx, account.id, GOOD_CARD, "test")
        self.assertEqual(self.world.subscribe(account, "team").status, Status.ACTIVE)

    def test_buying_before_the_trial_ends(self) -> None:
        subscription = self.world.subscribe(self.world.open(), "team")
        self.world.pass_days(5)
        bought = trials.buy_now(self.world.ctx, subscription)
        self.assertEqual((bought.status, bought.period_end), (Status.ACTIVE, date(2026, 4, 7)))
        self.world.pass_days(14)
        self.assertNotIn("Your free trial ends soon", self.world.mailer.subjects())
