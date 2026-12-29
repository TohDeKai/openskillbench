"""The form of a new comparison: what it offers, and how it becomes settings.

The settings are checked by the same rules as a settings file. The form adds which field is wrong.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from openskillsbench.app.library import InstalledSkill
from openskillsbench.designs import read_briefs
from openskillsbench.model import Brief, Model, Prices, Settings, SetupId, UserError
from openskillsbench.settings import KEY_HEADERS, THINKING, check_address, parse_settings
from openskillsbench.tasks import Kind, kind_of, known_tasks, task_folder, title_of

# What was typed or ticked, by the name of the field. A field can have several values.
Values = Mapping[str, Sequence[str]]

# The same as in examples/deepseek.toml.
DEEPSEEK = Model(
    address="https://api.deepseek.com/anthropic",
    name="deepseek-flash",
    key_variable="DEEPSEEK_API_KEY",
    key_header="x-api-key",
    prices=Prices(input=0.30, cache_write=0.30, cache_read=0.006, output=1.20),
)
STAND_IN, OTHER = "stand-in", "other"
# A model that is typed in gets a variable of its own, so that it never gets another model's key.
OTHER_KEY = "OPENSKILLSBENCH_API_KEY"
KEY = re.compile(r"[!-~]+")
FIRST_TASK, FIRST_BRIEFS = "heroes", 3
PRICES = ("input", "cache_write", "cache_read", "output")
NUMBERS = ("total", "per_review", "minutes")


@dataclass(frozen=True, slots=True)
class OfferedTask:
    id: str
    title: str
    kind: Kind
    briefs: tuple[Brief, ...] = ()


@dataclass(frozen=True, slots=True)
class Offer:
    """What there is to choose from."""

    skills: tuple[InstalledSkill, ...]
    tasks: tuple[OfferedTask, ...]
    models: tuple[Model, ...]


@dataclass(frozen=True, slots=True)
class Wanted:
    settings: Settings
    made_up: bool
    only: SetupId | None


class FormError(Exception):
    """What is wrong, by the name of the field."""

    def __init__(self, errors: Mapping[str, str]) -> None:
        super().__init__(", ".join(errors))
        self.errors = errors


def make_offer(skills: Sequence[InstalledSkill], used: Iterable[Model]) -> Offer:
    """Offer the models that were used before, the last one first, and DeepSeek."""
    models: dict[str, Model] = {}
    for model in (*used, DEEPSEEK):
        models.setdefault(model_id(model), model)
    return Offer(tuple(skills), tuple(map(_offered, known_tasks())), tuple(models.values()))


def _offered(task_id: str) -> OfferedTask:
    kind = kind_of(task_id)
    briefs = read_briefs(task_folder(task_id), ()).briefs if kind is Kind.DESIGNS else ()
    return OfferedTask(task_id, title_of(task_id), kind, briefs)


def model_id(model: Model) -> str:
    return f"{model.name} at {model.address}"


def first(values: Values, name: str) -> str:
    return next(iter(values.get(name, ())), "").strip()


def first_values(offer: Offer) -> Values:
    """A first comparison is free, and small enough to see how it works."""
    return {
        "task": [FIRST_TASK],
        "brief": _first_briefs(offer),
        "runs": ["1"],
        "model": [STAND_IN],
        "send_key_as": ["x-api-key"],
        "thinking": ["low"],
        "total": ["5"],
        "per_review": ["0.5"],
        "minutes": ["15"],
    }


def _first_briefs(offer: Offer, other_than: str = "") -> list[str]:
    tasks = (task for task in offer.tasks if task.id != other_than)
    return [f"{task.id}/{brief.id}" for task in tasks for brief in task.briefs[:FIRST_BRIEFS]]


def fill(settings: Settings, offer: Offer, *, made_up: bool, only: SetupId | None) -> Values:
    """The form that asks for these settings again."""
    names = {skill.folder.resolve(): skill.label for skill in offer.skills}
    one, two = (names.get(folder, str(folder)) for folder in settings.skills)
    task, limits, model = settings.task, settings.limits, settings.model
    offered = next((it for it in offer.tasks if it.id == task), None)
    briefs = settings.problems or tuple(it.id for it in (offered.briefs if offered else ()))
    known = model_id(model) in {model_id(it) for it in offer.models}
    return {
        **first_values(offer),
        "skill_a": [one],
        "skill_b": [two],
        "task": [task],
        "brief": [f"{task}/{name}" for name in briefs] + _first_briefs(offer, other_than=task),
        "problems": [" ".join(settings.problems)],
        "runs": [str(settings.runs)],
        "only": [task] if only else [],
        "model": [STAND_IN if made_up else model_id(model) if known else OTHER],
        "thinking": [model.thinking or ""],
        "total": [f"{limits.total_usd:g}"],
        "per_review": [f"{limits.review_usd:g}"],
        "minutes": [f"{limits.review_minutes:g}"],
        **({} if made_up or known else _model_fields(model)),
    }


def _model_fields(model: Model) -> Values:
    prices = {f"price_{name}": [f"{getattr(model.prices, name):g}"] for name in PRICES}
    return {
        "address": [model.address],
        "name": [model.name],
        "send_key_as": [model.key_header],
        **prices,
    }


def read(values: Values, offer: Offer, folder: Path) -> Wanted:
    """Turn the form into settings, or say everything that is wrong with it at once."""
    reader = _Reader(values, offer)
    raw = {
        "skills": [reader.skill("skill_a"), reader.skill("skill_b")],
        "runs": reader.whole_number("runs"),
        "limits": {name: reader.number(name) for name in NUMBERS},
        **reader.task(),
        **reader.model(),
    }
    if raw["skills"][0] and raw["skills"][0] == raw["skills"][1]:
        reader.errors["skill_b"] = "This is the same folder twice. Choose two different skills."
    reader.check_key()
    if reader.errors:
        raise FormError(reader.errors)
    try:
        settings = parse_settings(raw, folder)
    except UserError as error:
        # The rules above cover each field. This keeps a rule that they miss from being passed over.
        raise FormError({"form": str(error)}) from None
    # Designs are ranked against each other, so they always need all three setups.
    can_be_alone = settings.task in values.get("only", ()) and not raw.get("briefs")
    return Wanted(settings, first(values, "model") == STAND_IN, "none" if can_be_alone else None)


def typed_key(values: Values, offer: Offer) -> tuple[str, str] | None:
    """The key that was typed, with the only address that it may be sent to."""
    key, wanted = first(values, "key"), first(values, "model")
    models = {model_id(model): model.address for model in offer.models}
    address = first(values, "address").rstrip("/") if wanted == OTHER else models.get(wanted)
    return (address, key) if address and KEY.fullmatch(key) else None


def read_limits(values: Values) -> tuple[float, float]:
    """The two limits in dollars that can be raised when one of them is reached."""
    reader = _Reader(values, Offer((), (), ()))
    total, each = reader.number("total"), reader.number("per_review")
    if reader.errors:
        raise FormError(reader.errors)
    return total, each


def host_of(model: Model) -> str:
    return urlsplit(model.address).hostname or model.address


class _Reader:
    """Reads one field after another, and notes what is wrong."""

    def __init__(self, values: Values, offer: Offer) -> None:
        self._values = values
        self._offer = offer
        self.errors: dict[str, str] = {}

    def skill(self, name: str) -> str:
        text = first(self._values, name)
        if not text:
            self.errors[name] = "Choose a skill, or paste the folder that holds its SKILL.md."
        known = (str(skill.folder) for skill in self._offer.skills if skill.label == text)
        return next(known, text)

    def number(self, name: str, *, above_zero: bool = True) -> float:
        try:
            number = float(first(self._values, name))
        except ValueError:
            number = math.nan
        if not math.isfinite(number) or number < 0 or (above_zero and number == 0):
            least = "above zero" if above_zero else "of zero or more"
            self.errors[name] = f"Type a number {least}."
        return number

    def whole_number(self, name: str) -> int:
        text = first(self._values, name)
        if not (text.isascii() and text.isdigit() and int(text)):
            self.errors[name] = "Type a whole number above zero."
            return 0
        return int(text)

    def task(self) -> dict[str, Any]:
        wanted = first(self._values, "task")
        task = next((task for task in self._offer.tasks if task.id == wanted), None)
        if task is None:
            self.errors["task"] = "Choose a task."
            return {}
        if task.kind is Kind.PROBLEMS:
            names = re.findall(r"\w+", first(self._values, "problems"), re.ASCII)
            return {"task": task.id, "problems": list(dict.fromkeys(names))}
        if task.kind is Kind.DESIGNS:
            ticked = self._values.get("brief", ())
            briefs = [it.id for it in task.briefs if f"{task.id}/{it.id}" in ticked]
            if not briefs:
                self.errors["brief"] = "Tick at least one brief."
            return {"task": task.id, "briefs": briefs}
        return {"task": task.id}

    def model(self) -> dict[str, Any]:
        wanted, thinking = first(self._values, "model"), first(self._values, "thinking")
        if thinking and thinking not in THINKING:
            self.errors["thinking"] = "Choose how much the model thinks."
        if wanted == OTHER:
            return self._other_model(thinking)
        known = {STAND_IN: DEEPSEEK} | {model_id(model): model for model in self._offer.models}
        model = known.get(wanted)
        if model is None:
            self.errors["model"] = "Choose a model."
            return {}
        return _table(model, thinking, {it: getattr(model.prices, it) for it in PRICES})

    def _other_model(self, thinking: str) -> dict[str, Any]:
        address, name = first(self._values, "address"), first(self._values, "name")
        try:
            check_address(address)
        except UserError as error:
            self.errors["address"] = str(error).replace("model.address", "The address")
        if not name:
            self.errors["name"] = "Type the name that the provider uses for this model."
        header = KEY_HEADERS.get(first(self._values, "send_key_as"), "x-api-key")
        prices = {it: self.number(f"price_{it}", above_zero=False) for it in PRICES}
        model = Model(address, name, OTHER_KEY, header, DEEPSEEK.prices)
        return _table(model, thinking, prices)

    def check_key(self) -> None:
        key = first(self._values, "key")
        if key and not KEY.fullmatch(key):
            self.errors["key"] = (
                "A key has no spaces, line breaks or special letters. Copy it again."
            )


def _table(model: Model, thinking: str, prices: Mapping[str, float]) -> dict[str, Any]:
    """The parts of a settings file that are about the model."""
    about = {
        "address": model.address,
        "name": model.name,
        "key": model.key_variable,
        "send_key_as": model.key_header,
        "thinking": thinking,
    }
    return {"model": about, "prices": dict(prices)}
