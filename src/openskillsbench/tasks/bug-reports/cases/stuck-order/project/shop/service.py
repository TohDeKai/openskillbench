from shop.database import connect
from shop.events import Events
from shop.orders import PAID, PROCESSING, Orders


class Shop:
    def __init__(self, database, provider, send_receipt):
        connection = connect(database)
        self._orders = Orders(connection)
        self._events = Events(connection, self._orders, send_receipt)
        self._provider = provider

    def place_order(self, cents):
        if cents <= 0:
            raise ValueError("An order needs an amount above zero.")
        return self._orders.add(cents)

    def pay(self, order_id):
        order = self._orders.get(order_id)
        if order is None or order.status in (PAID, PROCESSING):
            raise ValueError(f"Order {order_id} cannot be paid now.")
        payment = self._provider.create_payment(order_id, order.cents)
        self._orders.start_payment(order_id, payment)

    def handle_event(self, event):
        return self._events.handle(event)

    def status(self, order_id):
        return self._orders.get(order_id).status
