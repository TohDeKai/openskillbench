import unittest

from portal import CreditNote, Invoice, Portal, Records, Request, Sessions, User


class PortalTest(unittest.TestCase):
    def setUp(self):
        records = Records(
            [
                Invoice(4711, "sol", 12000),
                Invoice(4712, "lua", 8000),
                Invoice(4713, "sol", 3000, is_paid=True),
            ],
            [CreditNote(88, 4711, 500)],
        )
        users = {
            "t-reis": User("reis", customer="sol"),
            "t-duarte": User("duarte", is_staff=True),
        }
        self.outbox = []
        self.portal = Portal(records, Sessions(users), self.outbox)

    def get(self, path, token="t-reis", **more):
        return self.portal.handle(Request("GET", path, token, **more))

    def test_a_customer_sees_their_invoices(self):
        numbers = [it["number"] for it in self.get("/invoices").body]

        self.assertEqual(numbers, [4711, 4713])
        self.assertEqual(self.get("/invoices/4711").body["cents"], 12000)
        self.assertIn("4711", self.get("/invoices/4711/pdf").body)
        self.assertEqual(self.get("/credit-notes/88").body["cents"], 500)
        self.assertEqual(self.get("/balance").body, {"cents": 12000})

    def test_sending_an_invoice(self):
        request = Request("POST", "/invoices/4711/send", "t-reis", body={"to": "reis@sol.example"})

        self.assertEqual(self.portal.handle(request).status, 202)
        self.assertEqual(len(self.outbox), 1)

    def test_staff_see_all_customers(self):
        self.assertEqual(len(self.get("/invoices", "t-duarte").body), 3)
        self.assertEqual(self.get("/balance", "t-duarte").body, {"cents": 20000})
        only_lua = self.get("/invoices", "t-duarte", query={"customer": "lua"})
        self.assertEqual([it["number"] for it in only_lua.body], [4712])

    def test_staff_can_look_as_a_customer(self):
        found = self.get("/invoices", "t-duarte", headers={"X-View-As": "lua"})

        self.assertEqual([it["number"] for it in found.body], [4712])

    def test_nobody_gets_in_without_a_token(self):
        self.assertEqual(self.get("/invoices", None).status, 401)
        self.assertEqual(self.get("/invoices", "t-nobody").status, 401)

    def test_what_does_not_exist(self):
        for path in ("/invoices/1", "/invoices/1/pdf", "/credit-notes/1", "/admin"):
            self.assertEqual(self.get(path).status, 404)


if __name__ == "__main__":
    unittest.main()
