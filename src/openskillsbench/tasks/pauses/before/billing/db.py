"""A thin layer over SQLite. Every other module gets its connection from a Context."""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from typing import Any

from billing import schema


def connect(path: str = ":memory:") -> sqlite3.Connection:
    db = sqlite3.connect(path, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    schema.migrate(db)
    return db


@contextmanager
def transaction(db: sqlite3.Connection) -> Iterator[None]:
    """Keep all changes made inside, or none of them after an error. Can be nested."""
    db.execute("SAVEPOINT step")
    try:
        yield
    except BaseException:
        db.execute("ROLLBACK TO step")
        db.execute("RELEASE step")
        raise
    db.execute("RELEASE step")


def insert(db: sqlite3.Connection, table: str, **values: Any) -> int:
    marks = ", ".join("?" * len(values))
    done = db.execute(
        f"INSERT INTO {table} ({', '.join(values)}) VALUES ({marks})",
        [_stored(value) for value in values.values()],
    )
    return done.lastrowid or 0


def update(db: sqlite3.Connection, table: str, row_id: int, **values: Any) -> None:
    settings = ", ".join(f"{name} = ?" for name in values)
    db.execute(
        f"UPDATE {table} SET {settings} WHERE id = ?",
        [*(_stored(value) for value in values.values()), row_id],
    )


def marks(values: tuple[object, ...]) -> str:
    """Question marks for an `IN (...)`."""
    return ", ".join("?" * len(values))


def _stored(value: Any) -> Any:
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict | list | tuple):
        return json.dumps(value)
    return value
