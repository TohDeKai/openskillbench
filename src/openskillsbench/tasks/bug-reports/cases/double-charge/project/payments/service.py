import logging

from payments.errors import AlreadyRefunded, UnknownPayment
from payments.ledger import Ledger

log = logging.getLogger(__name__)


class PaymentService:
    def __init__(self, database, provider):
        self._ledger = Ledger(database)
        self._provider = provider

    def pay(self, key, order_id, cents):
        if not key or cents <= 0:
            raise ValueError("A payment needs a key and an amount above zero.")
        paid = self._ledger.find(key)
        if paid:
            log.info("order %s was already paid with this key", paid.order_id)
            return paid
        reference = self._provider.charge(order_id, cents)
        return self._ledger.add(key, order_id, cents, reference)

    def refund(self, payment_id):
        payment = self._ledger.get(payment_id)
        if payment is None:
            raise UnknownPayment(f"There is no payment {payment_id}.")
        if payment.refunded:
            raise AlreadyRefunded(f"Payment {payment_id} was already refunded.")
        self._provider.refund(payment.reference)
        self._ledger.mark_refunded(payment_id)

    def total(self):
        """What the shop earned, in cents. Refunded payments do not count."""
        return self._ledger.total()
