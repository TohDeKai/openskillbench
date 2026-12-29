from dataclasses import dataclass

NEW, PROCESSING, PAID, FAILED = "new", "processing", "paid", "failed"


@dataclass(frozen=True)
class Order:
    id: int
    cents: int
    status: str
    payment: str | None


class Orders:
    def __init__(self, connection):
        self._connection = connection

    def add(self, cents):
        added = self._connection.execute(
            "INSERT INTO orders (cents, status) VALUES (?, ?)", (cents, NEW)
        )
        return added.lastrowid

    def get(self, order_id):
        return self._one("id = ?", order_id)

    def by_payment(self, payment):
        return self._one("payment = ?", payment)

    def start_payment(self, order_id, payment):
        self._connection.execute(
            "UPDATE orders SET payment = ?, status = ? WHERE id = ?",
            (payment, PROCESSING, order_id),
        )

    def set_status(self, order_id, status):
        self._connection.execute("UPDATE orders SET status = ? WHERE id = ?", (status, order_id))

    def _one(self, where, value):
        query = f"SELECT id, cents, status, payment FROM orders WHERE {where}"
        row = self._connection.execute(query, (value,)).fetchone()
        return Order(*row) if row else None
