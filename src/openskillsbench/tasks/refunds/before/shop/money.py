"""Sums on whole cents."""

from __future__ import annotations

from collections.abc import Sequence

TAX_PERCENT = 20


def tax_in(amount_cents: int) -> int:
    """The sales tax inside an amount, rounded down to a whole cent."""
    return amount_cents * TAX_PERCENT // (100 + TAX_PERCENT)


def share(amount_cents: int, weights: Sequence[int]) -> list[int]:
    """Split an amount by weight. The parts always add up to the amount."""
    parts: list[int] = []
    weight_so_far = 0
    for weight in weights:
        weight_so_far += weight
        parts.append(amount_cents * weight_so_far // sum(weights) - sum(parts))
    return parts


def in_dollars(amount_cents: int) -> str:
    return f"${amount_cents // 100}.{amount_cents % 100:02d}"
