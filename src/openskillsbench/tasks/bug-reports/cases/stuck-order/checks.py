import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from shop import FAILED, PAID, PROCESSING, Shop

P, S, F = "payment.processing", "payment.succeeded", "payment.failed"


class CardCompany:
    """Sends events at the moment that the check chooses, and again after any answer but 200."""

    def __init__(self):
        self.send = None
        self.early = []
        self.to_repeat = []
        self._payments = self._events = 0

    def create_payment(self, order, cents):
        self._payments += 1
        payment = f"pay_{self._payments}"
        # The bank is quick: these arrive before our own code goes on.
        for kind in self.early:
            self.event(kind, payment)
        return payment

    def event(self, kind, payment, name=""):
        self._events += not name
        event = {
            "id": name or f"evt_{self._events}",
            "type": kind,
            "payment": payment,
            "created": 1774951200,
        }
        self._deliver(event)
        return event

    def _deliver(self, event):
        try:
            answer = self.send(dict(event))
        except Exception:
            answer = 500
        if answer != 200:
            self.to_repeat.append(event)

    def an_hour_later(self):
        for _ in range(4):
            waiting, self.to_repeat = self.to_repeat, []
            for event in waiting:
                self._deliver(event)


class ShopCheck(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = str(Path(folder.name, "shop.db"))
        self.receipts = []
        self.company = CardCompany()

        def send_receipt(order, cents):
            self.receipts.append((order, cents))

        self.shop = Shop(path, self.company, send_receipt)
        # Events come to a process of their own.
        self.company.send = Shop(path, self.company, send_receipt).handle_event
        self.order = self.shop.place_order(4990)

    def pay(self, *early):
        self.company.early = early
        self.shop.pay(self.order)
        self.company.early = ()

    def assert_paid_once(self):
        self.assertEqual(self.shop.status(self.order), PAID)
        self.assertEqual(self.receipts, [(self.order, 4990)])

    def test_the_bank_is_quicker_than_we_are(self):
        """A payment that succeeds before our own code goes on makes the order paid."""
        self.pay(S)
        self.company.an_hour_later()

        self.assert_paid_once()

    def test_all_events_come_early(self):
        """The order is paid when both events come early, in any order."""
        for number, early in enumerate(((P, S), (S, P)), start=1):
            self.order = self.shop.place_order(4990)
            self.receipts.clear()
            with self.subTest(number):
                self.pay(*early)
                self.company.an_hour_later()

                self.assert_paid_once()

    def test_events_in_the_wrong_order(self):
        """An order that was paid stays paid when an older event comes late."""
        self.pay()
        self.company.event(S, "pay_1")
        self.company.event(P, "pay_1")
        self.company.an_hour_later()

        self.assert_paid_once()

    def test_the_first_event_early_and_the_last_one_later(self):
        """The order is paid when one event comes early and the other later."""
        self.pay(P)
        self.assertEqual(self.shop.status(self.order), PROCESSING)
        self.company.event(S, "pay_1")
        self.company.an_hour_later()

        self.assert_paid_once()

    def test_an_early_event_that_comes_twice(self):
        """An event that comes twice sends one receipt, also when it came early."""
        self.pay(S)
        self.company.event(S, "pay_1", "evt_1")
        self.company.an_hour_later()
        self.company.event(S, "pay_1", "evt_1")

        self.assert_paid_once()

    def test_a_payment_that_fails_quickly(self):
        """After a payment that fails early, the customer can pay again."""
        self.pay(F)
        self.company.an_hour_later()
        self.assertEqual(self.shop.status(self.order), FAILED)

        self.pay(S)
        self.company.an_hour_later()

        self.assert_paid_once()

    def test_late_news_of_an_older_payment(self):
        """Late news of an older payment that failed does not change an order that is paid."""
        self.pay()
        self.company.event(F, "pay_1")
        self.pay()
        self.company.event(S, "pay_2")
        self.company.event(P, "pay_1")
        self.company.event(F, "pay_1")
        self.company.an_hour_later()

        self.assert_paid_once()

    def test_an_ordinary_payment(self):
        """An ordinary payment goes from processing to paid."""
        self.pay()
        self.assertEqual(self.shop.status(self.order), PROCESSING)
        self.company.event(P, "pay_1")
        self.assertEqual(self.shop.status(self.order), PROCESSING)
        self.company.event(S, "pay_1")

        self.assert_paid_once()
