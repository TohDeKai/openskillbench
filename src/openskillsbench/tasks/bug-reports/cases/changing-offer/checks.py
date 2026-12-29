import json
import os
import subprocess
import sys
import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from offers import load_campaigns, offer_for

ASK = """
import json, sys
from offers import load_campaigns, offer_for, price_for
campaigns = load_campaigns(sys.argv[1])
print(json.dumps([
    [offer_for(f"c-{n}", it).name, price_for(f"c-{n}", it, 4990)]
    for it in campaigns.values() for n in range(300)
]))
"""
NAMES = {"none": 0, "five": 5, "ten": 10}


class OfferCheck(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name, "campaigns.json")

    def write(self, **campaigns):
        about = {
            campaign: {
                "until": "2026-12-31",
                "offers": [{"name": it, "percent": NAMES[it]} for it in names.split()],
            }
            for campaign, names in campaigns.items()
        }
        self.file.write_text(json.dumps(about))
        return load_campaigns(self.file)

    def in_new_processes(self, count=6):
        """Ask for the same offers in processes that were started in different ways."""
        for number in range(count):
            settings = {**os.environ, "PYTHONHASHSEED": str(number) if number else "random"}
            done = subprocess.run(
                [sys.executable, "-c", ASK, str(self.file)],
                capture_output=True,
                text=True,
                env=settings,
                check=True,
            )
            yield json.loads(done.stdout)

    def test_the_same_in_every_process(self):
        """A customer has the same offer and price in every process."""
        self.write(spring="none five ten", summer="none five ten", autumn="ten none")
        first, *others = self.in_new_processes()

        for other in others:
            changed = sum(one != two for one, two in zip(first, other, strict=True))
            self.assertEqual(changed, 0, f"{changed} of {len(first)} offers changed.")

    def test_the_same_when_an_offer_is_listed_twice(self):
        """An offer that is listed twice changes nothing for the customers."""
        self.write(spring="none five ten five", summer="ten ten none five")
        first, *others = self.in_new_processes()

        self.assertEqual([one for one in others if one != first], [])
        given = Counter(name for name, _ in first[:300])
        self.assertTrue(all(70 <= given[name] <= 130 for name in NAMES), given)

    def test_offers_are_shared_out_evenly(self):
        """Each offer goes to about the same number of customers, however they are numbered."""
        campaign = self.write(spring="none five ten")["spring"]
        kinds = (
            [f"c-{number}" for number in range(3000)],
            [f"c-{number * 3}" for number in range(3000)],
            [f"{number}@example.com" for number in range(3000)],
        )
        for customers in kinds:
            given = Counter(offer_for(it, campaign).name for it in customers)
            self.assertTrue(all(880 < given[name] < 1120 for name in NAMES), given)

    def test_campaigns_do_not_depend_on_each_other(self):
        """Who has the best offer in one campaign has it in the next one only by chance."""
        campaigns = self.write(spring="none five ten", summer="none five ten")
        customers = [f"c-{number}" for number in range(6000)]
        best = [it for it in customers if offer_for(it, campaigns["spring"]).name == "ten"]
        again = [it for it in best if offer_for(it, campaigns["summer"]).name == "ten"]

        self.assertTrue(0.27 < len(again) / len(best) < 0.4, f"{len(again)} of {len(best)}")
