from __future__ import annotations

import math
import re
import tomllib
from collections.abc import Mapping
from pathlib import Path
from typing import Any, get_args
from urllib.parse import urlsplit

from openskillsbench.model import (
    FREE,
    LOCAL_HOSTS,
    KeyHeader,
    Limits,
    Model,
    Prices,
    Settings,
    Thinking,
    UserError,
    is_on_this_computer,
)

VARIABLE_NAME = re.compile(r"[A-Z_][A-Z0-9_]*")
KEY_HEADERS: Mapping[str, KeyHeader] = {"x-api-key": "x-api-key", "bearer": "bearer"}
THINKING: tuple[Thinking, ...] = get_args(Thinking)
PRICES = ("input", "cache_write", "cache_read", "output")
# With 48,000, Claude Code had to shorten the conversation after every step or two, and gave up.
LEAST_CONTEXT = 64_000
# In dollars, for a model that costs nothing. It is never reached.
NO_LIMIT = 1.0


def load_settings(path: Path) -> Settings:
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise UserError(f"There is no settings file at {path}.") from None
    except (OSError, UnicodeDecodeError) as error:
        raise UserError(f"{path} cannot be read: {type(error).__name__}.") from None
    except tomllib.TOMLDecodeError as error:
        raise UserError(f"{path} is not valid TOML: {error}.") from None
    try:
        return parse_settings(raw, path.parent)
    except UserError as error:
        raise UserError(f"{path}: {error}") from None


def parse_settings(raw: dict[str, Any], folder: Path) -> Settings:
    """Check settings from a file or a form. The folder is where the skills are looked for."""
    known = ("skills", "runs", "task", "problems", "briefs", "model", "prices", "limits")
    top = _Table(raw, "", known)
    model = _model(top)
    return Settings(
        skills=_skills(top.take("skills"), folder),
        model=model,
        limits=_limits(top.table("limits", ("total", "per_review", "minutes")), model),
        runs=_runs(top.take("runs")),
        task=top.text("task"),
        problems=_chosen(top),
    )


class _Table:
    def __init__(self, raw: dict[str, Any], name: str, known: tuple[str, ...]) -> None:
        self._raw = raw
        self._prefix = f"{name}." if name else ""
        for key in raw:
            if key not in known:
                where = f"[{name}]" if name else "the top of the file"
                raise UserError(f"{key!r} is not a setting in {where}. Use: {', '.join(known)}.")

    def take(self, key: str, default: Any = None) -> Any:
        value = self._raw.get(key, default)
        if value is None:
            raise UserError(f"{self._prefix}{key} is missing.")
        return value

    def table(
        self, key: str, known: tuple[str, ...], default: dict[str, Any] | None = None
    ) -> _Table:
        value = self.take(key, default)
        if not isinstance(value, dict):
            raise UserError(f"{key} must be a [{key}] table.")
        return _Table(value, key, known)

    def text(self, key: str, default: str | None = None) -> str:
        value = self.take(key) if default is None else self._raw.get(key, default)
        if not isinstance(value, str) or not value.strip():
            raise UserError(f"{self._prefix}{key} must be text in quotes.")
        return value

    def number(self, key: str, *, above_zero: bool, default: float | None = None) -> float:
        value = self.take(key, default)
        is_number = isinstance(value, int | float) and not isinstance(value, bool)
        if not is_number or not math.isfinite(value) or value < 0 or (above_zero and value == 0):
            least = "above zero" if above_zero else "of zero or more"
            raise UserError(f"{self._prefix}{key} must be a number {least}.")
        return float(value)


def _skills(value: Any, folder: Path) -> tuple[Path, Path]:
    match value:
        case [str(first), str(second)]:
            one, two = ((folder / Path(name).expanduser()).resolve() for name in (first, second))
        case _:
            raise UserError("skills must list exactly two folders.")
    if one == two:
        raise UserError("skills lists the same folder twice. Choose two different skills.")
    return one, two


def _runs(value: Any) -> int:
    if type(value) is not int or value < 1:
        raise UserError("runs must be a whole number above zero.")
    return value


def _chosen(top: _Table) -> tuple[str, ...]:
    problems, briefs = _names(top, "problem"), _names(top, "brief")
    if problems and briefs:
        raise UserError("Use problems or briefs, not both. A task has only one of them.")
    return problems or briefs


def _names(top: _Table, part: str) -> tuple[str, ...]:
    value = top.take(f"{part}s", [])
    if not isinstance(value, list) or not all(isinstance(name, str) for name in value):
        raise UserError(f"{part}s must be a list of {part} names in quotes.")
    if len(set(value)) != len(value):
        raise UserError(f"{part}s names the same {part} twice.")
    return tuple(value)


def _limits(table: _Table, model: Model) -> Limits:
    default = NO_LIMIT if model.is_free else None
    return Limits(
        total_usd=table.number("total", above_zero=True, default=default),
        review_usd=table.number("per_review", above_zero=True, default=default),
        review_minutes=table.number("minutes", above_zero=True),
    )


def _model(top: _Table) -> Model:
    """A model on this computer needs no key and no prices, but then its context must be set.

    With prices, the address is taken for a program that passes the calls on to a provider.
    """
    known = ("address", "name", "key", "send_key_as", "thinking", "context")
    table = top.table("model", known)
    address = check_address(table.text("address"))
    is_local = is_on_this_computer(address)
    has_no_key = is_local and not table.take("key", "")
    free = dict.fromkeys(PRICES, 0) if is_local else None
    prices = _prices(top.table("prices", PRICES, free))
    key_header = KEY_HEADERS.get(table.text("send_key_as", "x-api-key"))
    if key_header is None:
        raise UserError(f"model.send_key_as must be one of: {', '.join(KEY_HEADERS)}.")
    return Model(
        address=address,
        name=table.text("name"),
        key_variable="" if has_no_key else _key_variable(table.text("key")),
        key_header=key_header,
        prices=prices,
        thinking=_thinking(table.take("thinking", "")),
        context=_context(table.take("context", ""), runs_here=is_local and prices == FREE),
    )


def _context(value: Any, *, runs_here: bool) -> int | None:
    if value == "" and runs_here:
        raise UserError(
            "model.context is missing. Set it to the number of tokens that the model was started "
            "with on this computer, such as 65536."
        )
    return None if value == "" else check_context(value)


def check_context(value: Any) -> int:
    if type(value) is not int:
        raise UserError("model.context must be a whole number of tokens, such as 65536.")
    if value < LEAST_CONTEXT:
        raise UserError(
            f"model.context must be at least {LEAST_CONTEXT:,} tokens. In less, Claude Code has "
            "no room to work. Start the model with more, and type that number."
        )
    return value


def _thinking(value: Any) -> Thinking | None:
    if value == "":
        return None
    level = next((level for level in THINKING if level == value), None)
    if level is None:
        raise UserError(f"model.thinking must be one of: {', '.join(THINKING)}.")
    return level


def _prices(table: _Table) -> Prices:
    return Prices(
        input=table.number("input", above_zero=False),
        cache_write=table.number("cache_write", above_zero=False),
        cache_read=table.number("cache_read", above_zero=False),
        output=table.number("output", above_zero=False),
    )


def _key_variable(name: str) -> str:
    if not VARIABLE_NAME.fullmatch(name):
        raise UserError(
            "model.key must be the NAME of an environment variable, such as DEEPSEEK_API_KEY. "
            "It looks like the key itself may have been pasted here. If so, take it out of the "
            "file and put it in an environment variable."
        )
    return name


def check_address(address: str) -> str:
    try:
        parts = urlsplit(address)
        host, _ = parts.hostname, parts.port
    except ValueError:
        raise UserError("model.address is not a valid web address.") from None
    is_safe = parts.scheme == "https" or (parts.scheme == "http" and host in LOCAL_HOSTS)
    if not host or not is_safe:
        raise UserError(
            "model.address must start with https://. "
            "Plain http:// is only for a model on this computer, at localhost."
        )
    if parts.username is not None or parts.query or parts.fragment:
        raise UserError("model.address must not hold a user name, a password, a ? or a #.")
    if host in LOCAL_HOSTS and parts.path.rstrip("/").endswith("/v1"):
        raise UserError("model.address must be given without /v1 at the end. That is added to it.")
    return address.rstrip("/")
