import json
import unittest

from loyalty import BadMessage, Club

PAID_AT = 1772445600
DAY = 24 * 60 * 60


def message(number, cents=1250, member="m-17", kind="order.paid"):
    return json.dumps(
        {
            "type": kind,
            "event_id": f"t4-{number}",
            "member_id": member,
            "total_cents": cents,
            "paid_at": PAID_AT,
        }
    )


class ClubTest(unittest.TestCase):
    def setUp(self):
        self.club = Club()

    def test_a_point_for_each_full_euro(self):
        self.club.handle(message(1, 1250))
        self.club.handle(message(2, 99))

        self.assertEqual(self.club.balance("m-17", PAID_AT), 12)

    def test_a_message_that_comes_twice_counts_once(self):
        self.club.handle(message(1))
        self.club.handle(message(1))

        self.assertEqual(self.club.balance("m-17", PAID_AT), 12)

    def test_a_refund_takes_the_points_back(self):
        self.club.handle(message(1))
        self.club.handle(message(2, kind="order.refunded"))

        self.assertEqual(self.club.balance("m-17", PAID_AT), 0)

    def test_guests_get_no_points(self):
        self.club.handle(message(1, member=None))

        self.assertEqual(self.club.members(), [])

    def test_points_end_after_a_year(self):
        self.club.handle(message(1))

        self.assertEqual(self.club.balance("m-17", PAID_AT + 364 * DAY), 12)
        self.assertEqual(self.club.balance("m-17", PAID_AT + 365 * DAY), 0)

    def test_what_is_not_json_is_put_aside(self):
        with self.assertRaises(BadMessage):
            self.club.handle("<order/>")


if __name__ == "__main__":
    unittest.main()
