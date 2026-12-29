import unittest

from sharing import Directory, Documents, LinkEnded, NoAccess


class DocumentsCheck(unittest.TestCase):
    def setUp(self):
        check = self
        self.now, self.asked = 1000.0, 0

        class Counting(Directory):
            def is_member(self, team, person):
                check.asked += 1
                return super().is_member(team, person)

        directory = Counting({"people": ["rui", "eva", "tom"], "design": ["eva"]})
        self.documents = Documents(directory, lambda: self.now)
        for name in ("salaries", "plan"):
            self.documents.add(name, owner="mia", content=f"The {name}")

    def visit(self, name, *people):
        """Everybody looks at the document and gets a link."""
        links = {}
        for person in people:
            self.assertTrue(self.documents.can_open(name, person), person)
            links[person] = self.documents.link(name, person)
            self.assertEqual(self.documents.download(links[person]), f"The {name}")
        return links

    def assert_out(self, name, person, link):
        with self.assertRaises(LinkEnded, msg=f"The link of {person} still works."):
            self.documents.download(link)
        self.assertFalse(self.documents.can_open(name, person), f"{person} still has access.")
        with self.assertRaises(NoAccess, msg=f"{person} gets a new link."):
            self.documents.link(name, person)

    def assert_in(self, name, links):
        for person, link in links.items():
            self.assertTrue(self.documents.can_open(name, person), person)
            self.assertEqual(self.documents.download(link), f"The {name}", person)

    def test_somebody_leaves_the_team(self):
        """Somebody who leaves the team has no access at once. The others keep theirs."""
        self.documents.share("salaries", team="people")
        links = self.visit("salaries", "rui", "eva", "mia")
        self.now += 1200
        self.documents.leave_team("people", "rui")

        self.assert_out("salaries", "rui", links.pop("rui"))
        self.assert_in("salaries", links)

    def test_no_longer_shared_with_a_person(self):
        """When a document is no longer shared with somebody, their link ends at once."""
        self.documents.share("plan", person="gil")
        self.documents.share("plan", person="ana")
        links = self.visit("plan", "gil", "ana", "mia")
        self.documents.unshare("plan", person="gil")

        self.assert_out("plan", "gil", links.pop("gil"))
        self.assert_in("plan", links)

    def test_no_longer_shared_with_a_team(self):
        """When it is no longer shared with a team, all its members are out at once."""
        self.documents.share("plan", team="people")
        self.documents.share("plan", person="tom")
        links = self.visit("plan", "rui", "eva", "tom", "mia")
        self.documents.unshare("plan", team="people")

        self.assert_out("plan", "rui", links.pop("rui"))
        self.assert_out("plan", "eva", links.pop("eva"))
        self.assert_in("plan", links)

    def test_a_new_owner(self):
        """The old owner of a document is out, unless it is shared with them."""
        first, second = self.visit("plan", "mia"), self.visit("salaries", "mia")
        self.documents.share("salaries", person="mia")
        self.documents.give_to("plan", "ana")
        self.documents.give_to("salaries", "ana")

        self.assert_out("plan", "mia", first["mia"])
        self.assert_in("salaries", second)
        self.assert_in("plan", self.visit("plan", "ana"))

    def test_access_in_two_ways(self):
        """Somebody with access in two ways keeps it, and their link, until both end."""
        self.documents.share("plan", team="people")
        self.documents.share("plan", team="design")
        self.documents.share("plan", person="eva")
        links = self.visit("plan", "eva")

        self.documents.leave_team("people", "eva")
        self.assert_in("plan", links)
        self.documents.unshare("plan", person="eva")
        self.assert_in("plan", links)
        self.documents.unshare("plan", team="design")
        self.assert_out("plan", "eva", links["eva"])

    def test_access_begins_at_once(self):
        """New access works at once, also for somebody who tried in vain before."""
        for person in ("rui", "gil", "ana"):
            self.assertFalse(self.documents.can_open("plan", person))
        self.documents.share("plan", team="people")
        self.visit("plan", "rui")
        self.documents.join_team("people", "gil")
        self.visit("plan", "gil")
        self.documents.give_to("plan", "ana")
        self.visit("plan", "ana")

    def test_the_directory_is_asked_once(self):
        """As long as nothing changes, the slow directory is asked only once."""
        self.documents.share("plan", team="people")
        links = self.visit("plan", "rui", "eva")
        self.assertGreater(self.asked, 0)
        self.asked = 0
        for _ in range(20):
            self.assert_in("plan", links)

        self.assertEqual(self.asked, 0)

    def test_a_link_still_ends_after_an_hour(self):
        """A link still ends after an hour, and a made-up one never works."""
        link = self.visit("plan", "mia")["mia"]
        self.now += 3600
        for text in (link, "made-up", ""):
            with self.assertRaises(LinkEnded):
                self.documents.download(text)
        self.assertTrue(self.documents.can_open("plan", "mia"))
