"""The list of payments, in a database file that all workers share."""

import sqlite3
from dataclasses import dataclass

TABLES = """
CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY,
    key TEXT NOT NULL UNIQUE,
    order_id TEXT NOT NULL,
    cents INTEGER NOT NULL,
    reference TEXT NOT NULL,
    refunded INTEGER NOT NULL DEFAULT 0
)
"""
COLUMNS = "id, key, order_id, cents, reference, refunded"


@dataclass(frozen=True)
class Payment:
    id: int
    key: str
    order_id: str
    cents: int
    reference: str
    refunded: bool


class Ledger:
    def __init__(self, path):
        self._connection = sqlite3.connect(path, timeout=10, isolation_level=None)
        self._connection.execute(TABLES)

    def find(self, key):
        return self._one("key = ?", key)

    def get(self, payment_id):
        return self._one("id = ?", payment_id)

    def add(self, key, order_id, cents, reference):
        self._connection.execute(
            "INSERT INTO payments (key, order_id, cents, reference) VALUES (?, ?, ?, ?) "
            "ON CONFLICT (key) DO NOTHING",
            (key, order_id, cents, reference),
        )
        return self.find(key)

    def mark_refunded(self, payment_id):
        self._connection.execute("UPDATE payments SET refunded = 1 WHERE id = ?", (payment_id,))

    def total(self):
        row = self._connection.execute("SELECT sum(cents) FROM payments WHERE refunded = 0")
        return row.fetchone()[0] or 0

    def _one(self, where, value):
        query = f"SELECT {COLUMNS} FROM payments WHERE {where}"
        row = self._connection.execute(query, (value,)).fetchone()
        return Payment(*row[:5], bool(row[5])) if row else None
