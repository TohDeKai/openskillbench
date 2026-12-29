import unittest
from datetime import date

from billing import accounts, addresses, coupons, documents, invoices, privacy
from billing.addresses import Address
from billing.api.request import Caller
from billing.errors import Invalid
from tests.world import World


class DocumentsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.world = World()
        self.account = self.world.open("Kiwi Trails", region="NZ")

    def test_an_invoice_to_print(self) -> None:
        coupons.create(self.world.ctx, "SPRING", 1000, 1, None)
        self.world.subscribe(self.account, "business", 2, coupon="SPRING")
        (invoice,) = invoices.of_account(self.world.ctx, self.account.id)
        text = documents.render(self.world.ctx, invoice)
        self.assertIn("2 x Business, 2 March 2026 to 2 April 2026", text)
        amounts = [line.split()[-1] for line in text.splitlines() if "$" in line]
        self.assertEqual(amounts, ["$120.00", "$120.00", "-$12.00", "$16.20", "$124.20"])
        self.assertIn("Paid on 2 March 2026.", text)
        self.assertLessEqual(max(map(len, text.splitlines())), documents.WIDTH)

    def test_the_address_is_on_it(self) -> None:
        self.world.subscribe(self.account)
        address = Address("Kiwi Trails Ltd", "1 Queen Street", "1010", "Auckland", "GST 12-345")
        addresses.save(self.world.ctx, self.account.id, address, "test")
        (invoice,) = invoices.of_account(self.world.ctx, self.account.id)
        text = self.world.ask(f"GET /invoices/{invoice.id}/document").body
        self.assertIn("Kiwi Trails Ltd\n1 Queen Street\n1010 Auckland\nTax number GST", text)
        stranger = Caller("someone", self.account.id + 1)
        answer = self.world.ask(f"GET /invoices/{invoice.id}/document", stranger)
        self.assertEqual(answer.status, 403)

    def test_an_address_can_be_changed_and_erased(self) -> None:
        path = f"/accounts/{self.account.id}/address"
        self.assertIsNone(self.world.ask(f"GET {path}").body)
        self.world.ask(f"PUT {path}", company="Kiwi", city="Auckland")
        self.world.ask(f"PUT {path}", company="Kiwi Trails", city="Wellington")
        self.assertEqual(self.world.ask(f"GET {path}").body["city"], "Wellington")
        accounts.close(self.world.ctx, self.account.id, "test")
        privacy.erase(self.world.ctx, self.account.id, "test")
        self.assertNotIn("Wellington", str(privacy.collect(self.world.ctx, self.account.id)))

    def test_an_address_that_would_not_fit(self) -> None:
        with self.assertRaises(Invalid):
            addresses.save(
                self.world.ctx, self.account.id, Address("K" * 81, "", "", "Auckland"), "test"
            )

    def test_an_unpaid_invoice(self) -> None:
        line = invoices.Line("Printed map", 1, 900)
        invoice = invoices.create(self.world.ctx, self.account.id, None, [line])
        self.assertIn("We will charge", documents.render(self.world.ctx, invoice))
        invoices.void(self.world.ctx, invoice)
        taken_back = invoices.get(self.world.ctx, invoice.id)
        self.assertIn("nothing to pay", documents.render(self.world.ctx, taken_back))
        self.assertEqual(taken_back.issued_on, date(2026, 3, 2))
