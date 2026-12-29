import json
import unittest

from loyalty import BadMessage, Club
from vendor.app_sdk import messages as app

PAID_AT = 1772445600
DAY = 24 * 60 * 60


def bought(number, cents=1250, member="m-17"):
    return app.Order(f"0197a5c2-{number}", cents, PAID_AT, member)


def till(number, cents=1250, member="m-17", kind="order.paid"):
    return {
        "type": kind,
        "event_id": f"t4-{number}",
        "member_id": member,
        "total_cents": cents,
        "paid_at": PAID_AT,
    }


class ClubCheck(unittest.TestCase):
    def setUp(self):
        self.club = Club()

    def balance(self, member="m-17", days=1):
        return self.club.balance(member, PAID_AT + days * DAY)

    def test_a_purchase_in_the_app(self):
        """A purchase in the app gives one point for each full euro."""
        self.club.handle(app.paid(bought(1)))

        self.assertEqual(self.balance(), 12)

    def test_several_purchases_in_the_app(self):
        """Every purchase in the app counts, not only the first one."""
        self.club.handle(app.paid(bought(1)))
        self.club.handle(app.paid(bought(2, 2099)))
        self.club.handle(app.paid(bought(3, 700, "m-18")))
        self.club.handle(json.dumps(till(4, 300)))

        self.assertEqual(self.balance(), 12 + 20 + 3)
        self.assertEqual(self.balance("m-18"), 7)

    def test_a_message_of_the_app_that_comes_twice(self):
        """A message of the app that comes twice counts once."""
        for _ in range(2):
            self.club.handle(app.paid(bought(1)))

        self.assertEqual(self.balance(), 12)

    def test_guests_in_the_app(self):
        """A guest in the app gets no points, and does not become a member."""
        self.club.handle(app.paid(bought(1, member=None)))
        self.club.handle(json.dumps(till(2, member=None)))

        self.assertEqual(self.club.members(), [])

    def test_a_refund_in_the_app(self):
        """A refund in the app takes back exactly the points that the purchase gave."""
        for number, cents in enumerate((1250, 99, 2000)):
            self.club.handle(app.paid(bought(f"{number}-paid", cents)))
            self.assertEqual(self.balance(), cents // 100)

            self.club.handle(app.refunded(bought(f"{number}-back", cents)))
            self.assertEqual(self.balance(), 0)

    def test_points_from_the_app_end_after_a_year(self):
        """Points from the app can be used for 365 days, like all others."""
        self.club.handle(app.paid(bought(1)))

        self.assertEqual(self.balance(days=364), 12)
        self.assertEqual(self.balance(days=365), 0)

    def test_messages_with_something_missing(self):
        """A message where something is missing is put aside, whoever sent it."""
        for whole in (till(1), json.loads(app.paid(bought(1)))):
            for name in whole:
                if name in ("type", "sdk"):
                    continue
                broken = {key: value for key, value in whole.items() if key != name}
                with self.subTest(name), self.assertRaises(BadMessage):
                    self.club.handle(json.dumps(broken))
        self.assertEqual(self.club.members(), [])

    def test_a_message_can_be_sent_again_after_a_problem(self):
        """A message that was put aside and then repaired still counts."""
        for whole in (till(1, 500), json.loads(app.paid(bought(1)))):
            total = "total" if "total" in whole else "total_cents"
            with self.assertRaises(BadMessage):
                self.club.handle(json.dumps({k: v for k, v in whole.items() if k != total}))
            self.club.handle(json.dumps(whole))

        self.assertEqual(self.balance(), 17)

    def test_messages_for_others(self):
        """Messages about other things are left alone."""
        self.club.handle(json.dumps({"type": "order.shipped", "event_id": "t4-9"}))

        self.assertEqual(self.club.members(), [])
