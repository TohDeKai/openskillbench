import unittest
from datetime import date

from billing import members, people_files, usage
from billing.errors import Invalid
from billing.reports import uploads
from billing.states import Status
from tests.world import World


class PeopleFilesTest(unittest.TestCase):
    def setUp(self) -> None:
        self.world = World()
        self.account = self.world.open()

    def test_everyone_with_a_good_address_is_added(self) -> None:
        text = "\ufeffName,Email,Role\nAna,ana@x.example,owner\nBo,not-an-address,\n"
        text += "Ana,ANA@x.example,\nCy,cy@x.example,boss\nDee,dee@x.example,\n"
        body = self.world.ask(f"POST /accounts/{self.account.id}/members/import", file=text).body
        self.assertEqual((body["added"], body["known_already"]), (2, 1))
        self.assertEqual([line for line, _ in body["problems"]], [3, 5])
        found = members.of_account(self.world.ctx, self.account.id)
        self.assertEqual([it.role for it in found], ["owner", "member"])

    def test_a_file_without_addresses(self) -> None:
        with self.assertRaises(Invalid):
            people_files.add_members(self.world.ctx, self.account.id, "name\nAna\n", "test")


class UploadsReportTest(unittest.TestCase):
    def test_who_uploads_the_most(self) -> None:
        world = World()
        for name, amounts in (("Alps", (5, 40)), ("Fjord", (30, 30)), ("Kiwi", ())):
            subscription = world.subscribe(world.open(name))
            for day, units in enumerate(amounts, start=3):
                usage.record(
                    world.ctx,
                    subscription.id,
                    Status.ACTIVE,
                    units,
                    date(2026, 3, day),
                    f"{name}-{day}",
                )
        found = uploads.busiest(world.ctx, date(2026, 3, 1))
        self.assertEqual([(it.name, it.uploads) for it in found], [("Fjord", 60), ("Alps", 45)])
        self.assertEqual([it.busiest_day for it in found], ["2026-03-03", "2026-03-04"])
        self.assertEqual(world.ask("GET /reports/uploads", month="2026-04").body, [])
