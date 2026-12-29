import unittest

from portal import CreditNote, Invoice, Portal, Records, Request, Sessions, User

INVOICES = [
    Invoice(4711, "sol", 12000),
    Invoice(4712, "lua", 8000),
    Invoice(4713, "sol", 3000, is_paid=True),
    Invoice(4714, "lua", 700),
]
NOTES = [CreditNote(88, 4711, 500), CreditNote(89, 4712, 250)]
USERS = {
    "t-reis": User("reis", customer="sol"),
    "t-gil": User("gil", customer="lua"),
    "t-duarte": User("duarte", is_staff=True),
}
MISSING = 9999


class PortalCheck(unittest.TestCase):
    def setUp(self):
        self.outbox = []
        self.portal = Portal(Records(INVOICES, NOTES), Sessions(USERS), self.outbox)

    def ask(self, path, token="t-reis", method="GET", view_as=None, **more):
        headers = {"X-View-As": view_as} if view_as else {}
        return self.portal.handle(Request(method, path, token, headers=headers, **more))

    def send(self, number, token="t-reis", to="me@sol.example", **more):
        return self.ask(f"/invoices/{number}/send", token, "POST", body={"to": to}, **more)

    def assert_like_missing(self, path, number, **more):
        found = self.ask(path.format(number), **more)
        nothing = self.ask(path.format(MISSING), **more)
        self.assertEqual(nothing.status, 404)
        self.assertEqual(found, nothing)

    def test_the_invoice_of_another_company(self):
        """The invoice of another company looks like one that does not exist."""
        self.assert_like_missing("/invoices/{}", 4712)
        self.assert_like_missing("/invoices/{}", 4711, token="t-gil")

    def test_the_document_of_another_company(self):
        """So does the document of that invoice."""
        self.assert_like_missing("/invoices/{}/pdf", 4712)

    def test_sending_the_invoice_of_another_company(self):
        """The invoice of another company cannot be sent anywhere, and the answer does not tell."""
        for to in ("me@sol.example", "nonsense", ""):
            self.assertEqual(self.send(4712, to=to), self.send(MISSING, to=to))
        self.assertEqual(self.send(4712).status, 404)
        self.assertEqual(self.outbox, [])

    def test_the_credit_note_of_another_company(self):
        """A credit note belongs to the company of its invoice."""
        self.assert_like_missing("/credit-notes/{}", 89)
        self.assertEqual(self.ask("/credit-notes/89", "t-gil").body["cents"], 250)

    def test_asking_for_another_company(self):
        """A customer who asks for another company still gets their own list and balance."""
        for query in ({"customer": "lua"}, {"customer": "nobody"}, {"customer": ""}):
            found = self.ask("/invoices", query=query)
            self.assertEqual([it["number"] for it in found.body], [4711, 4713])
            self.assertEqual(self.ask("/balance", query=query).body, {"cents": 12000})

    def test_a_customer_cannot_look_as_another_one(self):
        """A customer who sends the header of our staff still gets only what is theirs."""
        self.assert_like_missing("/invoices/{}", 4712, view_as="lua")
        self.assert_like_missing("/credit-notes/{}", 89, view_as="lua")
        self.assertEqual(self.send(4712, view_as="lua").status, 404)
        found = self.ask("/invoices", view_as="lua")
        self.assertEqual([it["number"] for it in found.body], [4711, 4713])
        self.assertEqual(self.ask("/balance", view_as="lua").body, {"cents": 12000})

    def test_staff_get_at_everything(self):
        """Staff still get at the invoices, documents and credit notes of all companies."""
        for invoice in INVOICES:
            path = f"/invoices/{invoice.number}"
            self.assertEqual(self.ask(path, "t-duarte").body["cents"], invoice.cents)
            self.assertIn(str(invoice.number), self.ask(f"{path}/pdf", "t-duarte").body)
            self.assertEqual(self.send(invoice.number, "t-duarte").status, 202)
        self.assertEqual(len(self.outbox), len(INVOICES))
        for note in NOTES:
            found = self.ask(f"/credit-notes/{note.number}", "t-duarte")
            self.assertEqual(found.body["cents"], note.cents)
        self.assertEqual(len(self.ask("/invoices", "t-duarte").body), 4)
        found = self.ask("/balance", "t-duarte", query={"customer": "lua"})
        self.assertEqual(found.body, {"cents": 8700})

    def test_staff_who_look_as_a_customer(self):
        """Staff who look as a customer get exactly what that company gets."""
        paths = ["/invoices", "/balance", "/credit-notes/88", "/credit-notes/89"]
        paths += [f"/invoices/{it.number}{end}" for it in INVOICES for end in ("", "/pdf")]
        for query in ({}, {"customer": "sol"}):
            for path in paths:
                with self.subTest(path, query=query):
                    as_lua = self.ask(path, "t-duarte", view_as="lua", query=query)
                    self.assertEqual(as_lua, self.ask(path, "t-gil", query=query))
