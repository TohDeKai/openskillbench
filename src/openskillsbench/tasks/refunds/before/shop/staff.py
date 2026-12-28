"""Who works here and what they may do."""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum


class Role(IntEnum):
    PACKER = 1
    SUPPORT = 2
    MANAGER = 3


@dataclass(frozen=True)
class Staff:
    name: str
    role: Role


class NotAllowed(Exception):
    """The staff member's role is too low."""


def check_role(staff: Staff, needed: Role) -> None:
    """Stop the request unless someone holds a role or a higher one."""
    if staff.role < needed:
        raise NotAllowed(f"This takes the role {needed.name.lower()} or higher.")
