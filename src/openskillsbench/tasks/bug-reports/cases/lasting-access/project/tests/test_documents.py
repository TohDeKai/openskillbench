import unittest

from sharing import Directory, Documents, LinkEnded, NoAccess


class DocumentsTest(unittest.TestCase):
    def setUp(self):
        self.now = 1000.0
        directory = Directory({"design": ["rui", "eva"]})
        self.documents = Documents(directory, lambda: self.now)
        self.documents.add("plan", owner="ana", content="The plan")

    def test_who_can_open_a_document(self):
        self.documents.share("plan", person="gil")
        self.documents.share("plan", team="design")

        for person in ("ana", "gil", "rui", "eva"):
            self.assertTrue(self.documents.can_open("plan", person))
        self.assertFalse(self.documents.can_open("plan", "tom"))

    def test_a_link_gives_the_content(self):
        self.documents.share("plan", person="gil")

        self.assertEqual(self.documents.download(self.documents.link("plan", "gil")), "The plan")

    def test_no_link_without_access(self):
        with self.assertRaises(NoAccess):
            self.documents.link("plan", "tom")

    def test_a_link_works_for_an_hour(self):
        link = self.documents.link("plan", "ana")
        self.now += 3599
        self.documents.download(link)
        self.now += 1

        with self.assertRaises(LinkEnded):
            self.documents.download(link)

    def test_nobody_can_open_what_is_not_shared_any_more(self):
        self.documents.share("plan", person="gil")
        self.assertTrue(self.documents.can_open("plan", "gil"))
        self.documents.unshare("plan", person="gil")

        self.assertFalse(self.documents.can_open("plan", "gil"))


if __name__ == "__main__":
    unittest.main()
