"""The services this one talks to, and stand-ins for development and tests."""

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class Charge:
    succeeded: bool
    receipt: str = ""
    message: str = ""


class Gateway(Protocol):
    def charge(self, card: str, amount: int, currency: str, reference: str) -> Charge:
        """Take money from a card. The same reference is never charged twice."""


class Mailer(Protocol):
    def send(self, to: str, subject: str, body: str) -> None: ...


class Http(Protocol):
    def post(self, url: str, body: str, headers: dict[str, str]) -> int:
        """Send a request and return the status code, or 0 if nobody answers."""


@dataclass
class SandboxGateway:
    """Accepts every card, except those that end in 0002."""

    charges: dict[str, tuple[str, int, str]] = field(default_factory=dict)

    def charge(self, card: str, amount: int, currency: str, reference: str) -> Charge:
        if card.endswith("0002"):
            return Charge(False, message="The card was declined.")
        self.charges.setdefault(reference, (card, amount, currency))
        return Charge(True, receipt=f"rc_{reference}")

    def taken(self, currency: str = "USD") -> int:
        return sum(amount for _, amount, paid_in in self.charges.values() if paid_in == currency)


@dataclass
class MemoryMailer:
    sent: list[tuple[str, str, str]] = field(default_factory=list)

    def send(self, to: str, subject: str, body: str) -> None:
        self.sent.append((to, subject, body))

    def subjects(self) -> list[str]:
        return [subject for _, subject, _ in self.sent]


@dataclass
class MemoryHttp:
    status: int = 200
    requests: list[tuple[str, str, dict[str, str]]] = field(default_factory=list)

    def post(self, url: str, body: str, headers: dict[str, str]) -> int:
        self.requests.append((url, body, headers))
        return self.status
