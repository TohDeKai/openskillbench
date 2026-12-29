import json
import unittest

from billing import cancellations, changes, entitlements, members, webhooks
from billing.errors import Conflict, Invalid
from billing.members import Role
from tests.world import World


class EntitlementsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.world = World()
        self.account = self.world.open()

    def test_features_follow_the_subscription(self) -> None:
        ctx = self.world.ctx
        self.assertEqual(entitlements.features(ctx, self.account.id), ())
        subscription = self.world.subscribe(self.account, "solo")
        self.assertEqual(entitlements.features(ctx, self.account.id), ("maps", "photos"))
        changes.change_plan(ctx, subscription, "business", "test")
        self.assertIn("sso", entitlements.features(ctx, self.account.id))
        cancellations.cancel_now(ctx, self.world.get(subscription), "test")
        self.assertEqual(entitlements.features(ctx, self.account.id), ())


class MembersTest(unittest.TestCase):
    def setUp(self) -> None:
        self.world = World()
        self.account = self.world.open()

    def _invite(self, name: str, role: Role = Role.MEMBER) -> members.Member:
        email = f"{name}@example.com"
        return members.invite(self.world.ctx, self.account.id, email, role, "test")

    def test_no_more_people_than_seats(self) -> None:
        ana, bo = self._invite("ana"), self._invite("bo")
        with self.assertRaises(Conflict):
            members.give_seat(self.world.ctx, self.account.id, ana.id, "test")
        self.world.subscribe(self.account)
        members.give_seat(self.world.ctx, self.account.id, ana.id, "test")
        with self.assertRaises(Conflict):
            members.give_seat(self.world.ctx, self.account.id, bo.id, "test")
        members.take_seat(self.world.ctx, self.account.id, ana.id, "test")
        self.assertTrue(members.give_seat(self.world.ctx, self.account.id, bo.id, "test").has_seat)

    def test_the_last_owner_stays(self) -> None:
        owner = self._invite("ana", Role.OWNER)
        with self.assertRaises(Conflict):
            members.remove(self.world.ctx, self.account.id, owner.id, "test")
        self._invite("bo", Role.OWNER)
        members.remove(self.world.ctx, self.account.id, owner.id, "test")
        self.assertEqual(len(members.of_account(self.world.ctx, self.account.id)), 1)


class WebhooksTest(unittest.TestCase):
    def setUp(self) -> None:
        self.world = World()
        self.account = self.world.open()

    def test_a_signed_message(self) -> None:
        url = "https://example.com/hook"
        _, secret = webhooks.add_endpoint(self.world.ctx, self.account.id, url)
        self.world.subscribe(self.account, seats=4)
        self.world.pass_days(1)
        ((sent_to, body, headers),) = self.world.http.requests
        self.assertEqual(sent_to, url)
        self.assertEqual(json.loads(body)["data"], {"plan": "business", "seats": 4})
        self.assertEqual(headers["Fieldnote-Signature"], webhooks.sign(secret, body))

    def test_trying_again_until_someone_answers(self) -> None:
        webhooks.add_endpoint(self.world.ctx, self.account.id, "https://example.com/hook")
        self.world.http.status = 0
        self.world.subscribe(self.account)
        self.world.pass_days(2)
        self.world.http.status = 200
        self.world.pass_days(2)
        self.assertEqual(len(self.world.http.requests), 3)

    def test_only_safe_addresses(self) -> None:
        with self.assertRaises(Invalid):
            webhooks.add_endpoint(self.world.ctx, self.account.id, "http://example.com/hook")
