"""Emails to customers."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Email:
    to: str
    text: str


class Outbox:
    """Emails waiting to be sent. Only the first email with a key is kept."""

    def __init__(self) -> None:
        self._emails: dict[str, Email] = {}

    def add(self, key: str, to: str, text: str) -> None:
        self._emails.setdefault(key, Email(to, text))

    def emails(self) -> list[Email]:
        return list(self._emails.values())
