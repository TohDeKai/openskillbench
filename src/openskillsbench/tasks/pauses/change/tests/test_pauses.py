import unittest
from datetime import date

from billing import invoices, pauses
from billing.errors import Conflict, Invalid
from billing.states import Status
from tests.world import World


class PauseTest(unittest.TestCase):
    def setUp(self) -> None:
        self.world = World("2026-04-01T12:00")
        self.account = self.world.open()
        self.subscription = self.world.subscribe(self.account, "business", 5)
        self.world.pass_days(10)

    def test_pausing_costs_a_tenth(self) -> None:
        paused = pauses.pause(self.world.ctx, self.subscription, 2, "Off season", "test")
        self.assertEqual(paused.status, Status.PAUSED)
        latest = invoices.of_account(self.world.ctx, self.account.id)[0]
        self.assertEqual((latest.total, latest.status), (2 * 3000, "paid"))

    def test_nothing_is_charged_during_a_pause(self) -> None:
        pauses.pause(self.world.ctx, self.subscription, 2, "", "test")
        taken = self.world.gateway.taken()
        self.world.pass_days(60)
        self.assertEqual(self.world.get(self.subscription).status, Status.PAUSED)
        self.assertEqual(self.world.gateway.taken(), taken)

    def test_it_starts_again_by_itself_with_the_days_that_were_left(self) -> None:
        pauses.pause(self.world.ctx, self.subscription, 1, "", "test")
        self.world.pass_days(30)
        resumed = self.world.get(self.subscription)
        self.assertEqual((resumed.status, resumed.period_end), (Status.ACTIVE, date(2026, 5, 31)))
        self.assertIn("Your subscription starts again soon", self.world.mailer.subjects())

    def test_coming_back_early(self) -> None:
        paused = pauses.pause(self.world.ctx, self.subscription, 3, "", "test")
        self.world.pass_days(12)
        resumed = pauses.resume(self.world.ctx, paused, "test")
        self.assertEqual((resumed.status, resumed.period_end), (Status.ACTIVE, date(2026, 5, 13)))
        with self.assertRaises(Conflict):
            pauses.resume(self.world.ctx, resumed, "test")

    def test_what_cannot_be_paused(self) -> None:
        with self.assertRaises(Invalid):
            pauses.pause(self.world.ctx, self.subscription, 4, "", "test")
        trial = self.world.subscribe(self.world.open("Fjord"), "team")
        with self.assertRaises(Conflict):
            pauses.pause(self.world.ctx, trial, 1, "", "test")

    def test_through_the_api(self) -> None:
        path = f"/subscriptions/{self.subscription.id}"
        paused = self.world.ask(f"POST {path}/pause", months=1, note="Snow").body
        self.assertEqual((paused["status"], paused["paused_until"]), ("paused", "2026-05-11"))
        self.assertIsNone(paused["renews_on"])
        (listed,) = self.world.ask(f"GET {path}/pauses").body
        self.assertEqual((listed["note"], listed["resumed_on"]), ("Snow", None))
        self.assertEqual(self.world.ask(f"POST {path}/resume").body["status"], "active")
        self.assertEqual(self.world.ask(f"POST {path}/pause", months=9).status, 400)

    def test_the_report(self) -> None:
        pauses.pause(self.world.ctx, self.subscription, 2, "", "test")
        (group,) = self.world.ask("GET /reports/pauses", month="2026-04").body
        self.assertEqual((group["plan"], group["pauses"], group["fees"]), ("business", 1, 6000))
