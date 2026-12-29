import sqlite3
from typing import NamedTuple

TABLE = """
CREATE TABLE IF NOT EXISTS sales (
    id INTEGER PRIMARY KEY,
    day TEXT NOT NULL,
    shop TEXT NOT NULL,
    item TEXT NOT NULL,
    pieces INTEGER NOT NULL,
    cents INTEGER NOT NULL
)
"""


class Sale(NamedTuple):
    day: str
    id: int
    shop: str
    item: str
    pieces: int
    cents: int


def connect(path):
    connection = sqlite3.connect(path, timeout=10)
    # With this, the shops can add sales while somebody reads.
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute(TABLE)
    return connection


def all_sales(connection):
    rows = connection.execute("SELECT day, id, shop, item, pieces, cents FROM sales")
    return [Sale(*row) for row in rows]
