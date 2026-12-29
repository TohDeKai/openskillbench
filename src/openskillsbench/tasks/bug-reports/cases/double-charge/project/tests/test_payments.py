import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from payments import AlreadyRefunded, CardDeclined, PaymentService, UnknownPayment


class Provider:
    def __init__(self):
        self.charges = []
        self.refunds = []
        self.declines = False

    def charge(self, order_id, cents):
        if self.declines:
            raise CardDeclined("No money on this card.")
        self.charges.append((order_id, cents))
        return f"ref-{len(self.charges)}"

    def refund(self, reference):
        self.refunds.append(reference)


class PaymentTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.provider = Provider()
        self.service = PaymentService(str(Path(folder.name, "payments.db")), self.provider)

    def test_a_payment_moves_money_once(self):
        payment = self.service.pay("k1", "order-1", 1250)

        self.assertEqual((payment.order_id, payment.cents), ("order-1", 1250))
        self.assertEqual(self.provider.charges, [("order-1", 1250)])

    def test_pressing_the_button_again_does_not_charge_again(self):
        first = self.service.pay("k1", "order-1", 1250)
        second = self.service.pay("k1", "order-1", 1250)

        self.assertEqual(first, second)
        self.assertEqual(len(self.provider.charges), 1)

    def test_a_declined_card_can_be_tried_again(self):
        self.provider.declines = True
        with self.assertRaises(CardDeclined):
            self.service.pay("k1", "order-1", 1250)
        self.provider.declines = False

        self.assertEqual(self.service.pay("k1", "order-1", 1250).cents, 1250)

    def test_a_refund_happens_once(self):
        payment = self.service.pay("k1", "order-1", 1250)
        self.service.refund(payment.id)

        with self.assertRaises(AlreadyRefunded):
            self.service.refund(payment.id)
        self.assertEqual(self.provider.refunds, ["ref-1"])
        self.assertEqual(self.service.total(), 0)

    def test_a_payment_that_does_not_exist_cannot_be_refunded(self):
        with self.assertRaises(UnknownPayment):
            self.service.refund(7)


if __name__ == "__main__":
    unittest.main()
