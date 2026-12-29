import sqlite3

TABLE = """
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY,
    placed_at TEXT NOT NULL,
    cents INTEGER NOT NULL
)
"""


def connect(path):
    connection = sqlite3.connect(path)
    connection.execute(TABLE)
    return connection


def orders_between(connection, start, end):
    """The orders from `start` until just before `end`, the oldest first."""
    return connection.execute(
        "SELECT id, placed_at, cents FROM orders "
        "WHERE placed_at >= ? AND placed_at < ? ORDER BY placed_at, id",
        (start.isoformat(), end.isoformat()),
    ).fetchall()


def cents_by_month(connection, year):
    rows = connection.execute(
        "SELECT substr(placed_at, 6, 2), sum(cents) FROM orders "
        "WHERE substr(placed_at, 1, 4) = ? GROUP BY 1",
        (str(year),),
    )
    return {int(month): cents for month, cents in rows}
