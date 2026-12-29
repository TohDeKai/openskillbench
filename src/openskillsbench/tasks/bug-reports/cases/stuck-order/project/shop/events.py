import logging

from shop.orders import FAILED, PAID, PROCESSING

log = logging.getLogger(__name__)

STATUS = {
    "payment.processing": PROCESSING,
    "payment.succeeded": PAID,
    "payment.failed": FAILED,
}
OK = 200


class Events:
    """Deals with what the card company tells us."""

    def __init__(self, connection, orders, send_receipt):
        self._connection = connection
        self._orders = orders
        self._send_receipt = send_receipt

    def handle(self, event):
        if event["type"] not in STATUS:
            return OK
        if not self._is_new(event):
            log.info("event %s came again", event["id"])
            return OK
        order = self._orders.by_payment(event["payment"])
        if order is None:
            log.info("event %s is not about one of our orders", event["id"])
            return OK
        status = STATUS[event["type"]]
        self._orders.set_status(order.id, status)
        if status == PAID:
            self._send_receipt(order.id, order.cents)
        return OK

    def _is_new(self, event):
        added = self._connection.execute(
            "INSERT OR IGNORE INTO events VALUES (?, ?, ?)",
            (event["id"], event["type"], event["payment"]),
        )
        return added.rowcount == 1
