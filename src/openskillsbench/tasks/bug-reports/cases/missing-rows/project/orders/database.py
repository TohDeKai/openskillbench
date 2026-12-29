import sqlite3
from typing import NamedTuple

DRAFT = "draft"
TABLE = """
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY,
    customer TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    status TEXT NOT NULL,
    cents INTEGER NOT NULL
)
"""


class Order(NamedTuple):
    id: int
    created_at: int
    status: str
    cents: int


def connect(path):
    connection = sqlite3.connect(path)
    connection.execute(TABLE)
    return connection


def newest_orders(connection, customer, limit, before=None):
    """The newest orders of this customer, or the newest ones before a moment."""
    rows = connection.execute(
        "SELECT id, created_at, status, cents FROM orders "
        "WHERE customer = ? AND (? IS NULL OR created_at < ?) "
        "ORDER BY created_at DESC, id DESC LIMIT ?",
        (customer, before, before, limit),
    )
    return [Order(*row) for row in rows]
