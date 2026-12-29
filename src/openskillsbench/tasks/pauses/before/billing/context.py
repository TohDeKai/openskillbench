import sqlite3
from dataclasses import dataclass

from billing.clock import Clock
from billing.outside import Gateway, Http, Mailer


@dataclass(frozen=True)
class Context:
    """Everything a piece of work needs from outside."""

    db: sqlite3.Connection
    clock: Clock
    gateway: Gateway
    mailer: Mailer
    http: Http
