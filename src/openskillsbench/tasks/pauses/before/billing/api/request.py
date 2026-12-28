import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from billing.errors import Forbidden, Invalid


@dataclass(frozen=True)
class Caller:
    """Who sends a request. A customer has an account, and staff do not."""

    name: str
    account_id: int | None = None

    @property
    def is_staff(self) -> bool:
        return self.account_id is None


@dataclass(frozen=True)
class Request:
    method: str
    path: str
    caller: Caller
    body: Mapping[str, Any] = field(default_factory=dict)
    # The numbers in the path, by name. The router fills these in.
    ids: Mapping[str, int] = field(default_factory=dict)

    def text(self, name: str, default: str | None = None) -> str:
        value = self.body.get(name, default)
        if not isinstance(value, str) or (default is None and not value.strip()):
            raise Invalid(f"`{name}` must be text.")
        return value.strip()

    def whole(self, name: str, low: int, high: int) -> int:
        value = self.body.get(name)
        if type(value) is not int or not low <= value <= high:
            raise Invalid(f"`{name}` must be a whole number from {low} to {high}.")
        return value

    def month(self, name: str = "month") -> date:
        value = self.body.get(name)
        if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}", value):
            raise Invalid(f"`{name}` must look like 2026-03.")
        try:
            return date.fromisoformat(f"{value}-01")
        except ValueError as error:
            raise Invalid(f"`{name}` must look like 2026-03.") from error

    def staff_only(self) -> None:
        if not self.caller.is_staff:
            raise Forbidden("Only staff can do this.")

    def for_account(self, account_id: int) -> int:
        """Check that the caller may see this account, and return its number."""
        if not self.caller.is_staff and self.caller.account_id != account_id:
            raise Forbidden("This belongs to another account.")
        return account_id


@dataclass(frozen=True)
class Response:
    status: int
    body: Any
