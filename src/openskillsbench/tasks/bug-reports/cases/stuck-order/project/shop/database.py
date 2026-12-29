import sqlite3

TABLES = """
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY,
    cents INTEGER NOT NULL,
    status TEXT NOT NULL,
    payment TEXT
);
CREATE TABLE IF NOT EXISTS events (
    id TEXT PRIMARY KEY,
    type TEXT NOT NULL,
    payment TEXT NOT NULL
);
"""


def connect(path):
    # Without a transaction of its own, each statement is saved right away.
    connection = sqlite3.connect(path, timeout=5, isolation_level=None)
    connection.executescript(TABLES)
    return connection
