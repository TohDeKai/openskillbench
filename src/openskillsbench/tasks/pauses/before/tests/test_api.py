import unittest

from billing.api.request import Caller
from tests.world import GOOD_CARD, World


class ApiTest(unittest.TestCase):
    def setUp(self) -> None:
        self.world = World()
        opened = self.world.ask(
            "POST /accounts",
            name="Kiwi Trails",
            email="hello@kiwi.example",
            currency="USD",
            zone="Pacific/Auckland",
            region="NZ",
        )
        self.account = opened.body["id"]
        self.customer = Caller("mere", self.account)

    def test_a_customer_from_start_to_end(self) -> None:
        ask, me = self.world.ask, self.customer
        ask(f"PUT /accounts/{self.account}/card", me, card=GOOD_CARD)
        started = ask(f"POST /accounts/{self.account}/subscriptions", me, plan="team", seats=2)
        self.assertEqual(started.body["status"], "trial")
        path = f"/subscriptions/{started.body['id']}"
        self.assertEqual(ask(f"POST {path}/buy-now", me).body["renews_on"], "2026-04-03")
        self.assertEqual(ask(f"PUT {path}/seats", me, seats=3).body["seats"], 3)
        self.assertEqual(ask(f"PUT {path}/plan", me, plan="business").body["plan"], "business")
        self.assertTrue(ask(f"POST {path}/usage", me, units=5, reference="x").body["recorded"])
        self.assertFalse(ask(f"POST {path}/usage", me, units=5, reference="x").body["recorded"])
        self.assertEqual(ask(f"GET {path}/usage", me).body, {"used": 5, "included": 30000})
        ending = ask(f"POST {path}/cancel", me).body
        self.assertEqual((ending["renews_on"], ending["ends_on"]), (None, "2026-04-03"))
        self.assertEqual(ask(f"POST {path}/keep", me).body["ends_on"], None)
        self.assertEqual(ask(f"POST {path}/cancel", me, when="now").body["status"], "cancelled")
        shown = ask(f"GET /accounts/{self.account}", me).body
        self.assertIsNone(shown["subscription"])
        self.assertGreater(shown["credit"], 0)

    def test_a_customer_sees_only_their_own_account(self) -> None:
        self.world.ask(f"PUT /accounts/{self.account}/card", card=GOOD_CARD)
        started = self.world.ask(
            f"POST /accounts/{self.account}/subscriptions", plan="solo", seats=1
        )
        stranger = Caller("someone", self.account + 1)
        for route in (
            f"GET /accounts/{self.account}",
            f"GET /accounts/{self.account}/invoices",
            f"GET /accounts/{self.account}/members",
            f"GET /subscriptions/{started.body['id']}",
            f"POST /subscriptions/{started.body['id']}/cancel",
        ):
            self.assertEqual(self.world.ask(route, stranger).status, 403, route)

    def test_staff_pages(self) -> None:
        for route in ("GET /reports/recurring", "GET /exports/subscriptions"):
            self.assertEqual(self.world.ask(route).status, 200)
            self.assertEqual(self.world.ask(route, self.customer).status, 403)
        found = self.world.ask("GET /accounts", text="kiwi").body
        self.assertEqual([account["id"] for account in found], [self.account])

    def test_requests_that_make_no_sense(self) -> None:
        ask = self.world.ask
        self.assertEqual(ask("GET /nowhere").status, 404)
        self.assertEqual(ask("GET /accounts/999").status, 404)
        self.assertEqual(ask("GET /reports/churn", month="March").status, 400)
        contact = f"PUT /accounts/{self.account}/contact"
        self.assertEqual(ask(contact, name="", email="").status, 400)
        path = f"POST /accounts/{self.account}/subscriptions"
        self.assertEqual(ask(path, plan="team", seats="2").status, 400)
        self.assertEqual(ask(path, plan="huge", seats=2).status, 400)

    def test_a_declined_card_changes_nothing(self) -> None:
        self.world.ask(f"PUT /accounts/{self.account}/card", card="tok_0002")
        path = f"POST /accounts/{self.account}/subscriptions"
        self.assertEqual(self.world.ask(path, plan="business", seats=1).status, 402)
        self.assertEqual(self.world.ask(f"GET /accounts/{self.account}/invoices").body, [])
