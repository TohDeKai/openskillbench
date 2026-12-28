"""What the shop needs from its payment provider."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class PaymentError(Exception):
    """The provider did not say yes. Staff see the message."""


class Refused(PaymentError):
    """The provider said no, and no money moved."""


class NoAnswer(PaymentError):
    """The provider did not answer in time. The money may have moved or not."""


@dataclass(frozen=True)
class Receipt:
    id: str
    amount_cents: int


class Gateway(Protocol):
    def charge(self, customer: str, amount_cents: int) -> Receipt:
        """Take money from a customer. This waits until the answer is final."""
        ...

    def refund(self, charge_id: str, amount_cents: int, reference: str) -> Receipt:
        """Pay back part or all of a charge.

        The provider pays each reference once. After no answer, ask again with the
        same reference: it returns the first receipt if the money had moved, and
        pays if it had not.
        """
        ...


class SandboxGateway:
    """Follows the provider's rules without moving real money."""

    def __init__(self) -> None:
        self.charges: dict[str, Receipt] = {}
        self.refunds: dict[str, Receipt] = {}
        self.is_refusing = False
        self.is_slow = False

    def charge(self, customer: str, amount_cents: int) -> Receipt:
        self._check(amount_cents)
        receipt = Receipt(f"ch_{len(self.charges) + 1}", amount_cents)
        self.charges[receipt.id] = receipt
        return receipt

    def refund(self, charge_id: str, amount_cents: int, reference: str) -> Receipt:
        if reference not in self.refunds:
            self._check(amount_cents)
            if charge_id not in self.charges:
                raise Refused(f"There is no charge {charge_id}.")
            self.refunds[reference] = Receipt(f"re_{len(self.refunds) + 1}", amount_cents)
        if self.is_slow:
            raise NoAnswer("The payment provider did not answer. Try again.")
        return self.refunds[reference]

    def _check(self, amount_cents: int) -> None:
        if self.is_refusing:
            raise Refused("The payment provider refused.")
        if amount_cents <= 0:
            raise Refused("The amount must be above zero.")
