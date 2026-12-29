import unittest
from collections import Counter
from datetime import date
from pathlib import Path

from offers import load_campaigns, offer_for, price_for

FILE = Path(__file__).parent.parent / "campaigns.json"


class OfferTest(unittest.TestCase):
    def setUp(self):
        self.campaigns = load_campaigns(FILE)
        self.spring = self.campaigns["spring"]

    def test_an_offer_that_is_listed_twice_counts_once(self):
        self.assertEqual(sorted(it.name for it in self.spring.offers), ["five", "none", "ten"])
        self.assertEqual(self.spring.until, date(2026, 5, 31))

    def test_a_customer_keeps_the_same_offer(self):
        for number in range(50):
            offers = {offer_for(f"c-{number}", self.spring) for _ in range(5)}
            self.assertEqual(len(offers), 1)

    def test_every_offer_goes_to_about_a_third(self):
        given = Counter(offer_for(f"c-{number}", self.spring).name for number in range(3000))

        self.assertEqual(len(given), 3)
        for count in given.values():
            self.assertTrue(850 < count < 1150, given)

    def test_the_price_has_the_discount_of_the_offer(self):
        prices = {"none": 4990, "five": 4740, "ten": 4491}
        for number in range(20):
            name = offer_for(f"c-{number}", self.spring).name
            self.assertEqual(price_for(f"c-{number}", self.spring, 4990), prices[name])


if __name__ == "__main__":
    unittest.main()
