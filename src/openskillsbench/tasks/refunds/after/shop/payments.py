"""What the shop needs from its payment provider."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class PaymentError(Exception):
    """The provider refused, and no money moved."""


@dataclass(frozen=True)
class Receipt:
    id: str
    amount_cents: int


class Gateway(Protocol):
    def charge(self, customer: str, amount_cents: int) -> Receipt: ...

    def refund(self, charge_id: str, amount_cents: int, reference: str) -> Receipt:
        """Pay back part or all of a charge.

        The provider pays each reference once. Sending a reference again returns
        the first receipt and moves no money, so a request is safe to repeat.
        """
        ...


class SandboxGateway:
    """Follows the provider's rules without moving real money."""

    def __init__(self) -> None:
        self.charges: dict[str, Receipt] = {}
        self.refunds: dict[str, Receipt] = {}
        self.is_refusing = False

    def charge(self, customer: str, amount_cents: int) -> Receipt:
        self._check(amount_cents)
        receipt = Receipt(f"ch_{len(self.charges) + 1}", amount_cents)
        self.charges[receipt.id] = receipt
        return receipt

    def refund(self, charge_id: str, amount_cents: int, reference: str) -> Receipt:
        if reference in self.refunds:
            return self.refunds[reference]
        self._check(amount_cents)
        if charge_id not in self.charges:
            raise PaymentError(f"Unknown charge {charge_id}.")
        receipt = Receipt(f"re_{len(self.refunds) + 1}", amount_cents)
        self.refunds[reference] = receipt
        return receipt

    def _check(self, amount_cents: int) -> None:
        if self.is_refusing:
            raise PaymentError("The provider is not taking requests.")
        if amount_cents <= 0:
            raise PaymentError("The amount must be above zero.")
