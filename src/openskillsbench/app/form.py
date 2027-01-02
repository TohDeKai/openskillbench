"""The form of a new comparison: what it offers, and how it becomes settings.

The settings are checked by the same rules as a settings file. The form adds which field is wrong.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from openskillsbench.app.library import Baseline, InstalledSkill, Measured
from openskillsbench.designs import read_briefs
from openskillsbench.fixes import read_cases
from openskillsbench.model import (
    FREE,
    Model,
    Prices,
    Settings,
    SetupId,
    UserError,
)
from openskillsbench.problems import read_titles
from openskillsbench.settings import (
    KEY_HEADERS,
    PRICES,
    THINKING,
    check_address,
    check_context,
    parse_settings,
)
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
# Measured for the README, in five reviews each. A run on this computer counts for more.
KNOWN_BASELINES = (
    Baseline("refunds", DEEPSEEK.name, 5.8, 6, 5, is_ours=True),
    Baseline("pauses", DEEPSEEK.name, 17.4, 18, 5, is_ours=True),
)
STAND_IN, OTHER, LOCAL = "stand-in", "other", "local"
# A model that is typed in gets a variable of its own, so that it never gets another model's key.
OTHER_KEY = "OPENSKILLSBENCH_API_KEY"
NOT_HERE = (
    "Type an address on this computer, such as http://localhost:11434. "
    "For a provider, choose “Another model”."
)
FREE_HERE = "For a free model at this address, choose “A model on this computer”."
KEY = re.compile(r"[!-~]+")
# Some problems have a title from a web address, such as "longest-special-path".
FROM_ADDRESS = re.compile(r"[a-z0-9]+(-[a-z0-9]+)+")
# The tasks whose parts can be tried without a skill first, to find the ones that are too easy.
CAN_BE_MEASURED = (Kind.FIXES, Kind.PROBLEMS)
FIRST_TASK, FIRST_BRIEFS = "heroes", 3
NUMBERS = ("total", "per_review", "minutes")


@dataclass(frozen=True, slots=True)
class Part:
    """A brief, a bug or a problem, which can be ticked on its own."""

    id: str
    title: str
    note: str = ""


@dataclass(frozen=True, slots=True)
class OfferedTask:
    id: str
    title: str
    kind: Kind
    parts: tuple[Part, ...] = ()
    # Why the parts cannot be shown, and what to do about it.
    missing: str = ""
    measured: tuple[Measured, ...] = ()
    # The models that got nearly all of it right without a skill, so that a skill cannot show.
    too_easy: tuple[Baseline, ...] = ()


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


def make_offer(
    skills: Sequence[InstalledSkill],
    used: Iterable[Model],
    measured: Iterable[Measured] = (),
    found: Iterable[Baseline] = (),
) -> Offer:
    """Offer the models that were used before, the last one first, and DeepSeek."""
    models: dict[str, Model] = {}
    for model in (*used, DEEPSEEK):
        models.setdefault(model_id(model), model)
    rounds, easy = tuple(measured), too_easy(found)
    tasks = tuple(_offered(task_id, rounds, easy) for task_id in known_tasks())
    return Offer(tuple(skills), tasks, tuple(models.values()))


def too_easy(found: Iterable[Baseline]) -> tuple[Baseline, ...]:
    """What was found here comes first. What we measured counts only for what was not."""
    baselines: dict[tuple[str, str], Baseline] = {}
    for it in (*found, *KNOWN_BASELINES):
        baselines.setdefault((it.task, it.model), it)
    return tuple(it for it in baselines.values() if it.is_too_easy)


def _offered(task_id: str, measured: Iterable[Measured], easy: Iterable[Baseline]) -> OfferedTask:
    kind, title = kind_of(task_id), title_of(task_id)
    easy_here = tuple(it for it in easy if it.task == task_id)
    try:
        parts = _parts(kind, task_folder(task_id))
    except UserError as error:
        return OfferedTask(task_id, title, kind, missing=str(error), too_easy=easy_here)
    names = {part.id for part in parts}
    # A task can lose a part that an older round still names.
    rounds = (
        replace(it, wrong=tuple(name for name in it.wrong if name in names))
        for it in measured
        if it.task == task_id
    )
    wrong = tuple(it for it in rounds if it.wrong)
    return OfferedTask(task_id, title, kind, parts, measured=wrong, too_easy=easy_here)


def _parts(kind: Kind, folder: Path) -> tuple[Part, ...]:
    if kind is Kind.DESIGNS:
        return tuple(Part(it.id, it.title) for it in read_briefs(folder).briefs)
    if kind is Kind.FIXES:
        return tuple(Part(it.id, it.title, it.group) for it in read_cases(folder).problems)
    if kind is Kind.PROBLEMS:
        return tuple(Part(name, _readable(title), name) for name, title in read_titles(folder))
    return ()


def _readable(title: str) -> str:
    return title.replace("-", " ").capitalize() if FROM_ADDRESS.fullmatch(title) else title


def model_id(model: Model) -> str:
    return f"{model.name} at {model.address}"


def first(values: Values, name: str) -> str:
    return next(iter(values.get(name, ())), "").strip()


def first_values(offer: Offer) -> Values:
    """A first comparison is free, and small enough to see how it works."""
    return {
        "task": [FIRST_TASK],
        "part": _first_parts(offer),
        "only": _measured_first(offer),
        "runs": ["1"],
        "model": [STAND_IN],
        "send_key_as": ["x-api-key"],
        "context": ["65536"],
        "thinking": ["low"],
        "total": ["5"],
        "per_review": ["0.5"],
        "minutes": ["15"],
    }


def without_skills(values: Values) -> Values:
    """A new comparison can start from the last one, but its two skills are chosen again."""
    return {**values, "skill_a": [""], "skill_b": [""]}


def _first_parts(offer: Offer, other_than: str = "") -> list[str]:
    return [
        f"{task.id}/{part.id}"
        for task in offer.tasks
        if task.id != other_than
        for part in task.parts[: FIRST_BRIEFS if task.kind is Kind.DESIGNS else None]
    ]


def _measured_first(offer: Offer, other_than: str = "") -> list[str]:
    """Nobody knows yet which of these bugs and problems a model gets right without help."""
    tasks = (task for task in offer.tasks if task.id != other_than)
    return [task.id for task in tasks if task.kind in CAN_BE_MEASURED]


def fill(settings: Settings, offer: Offer, *, made_up: bool, only: SetupId | None) -> Values:
    """The form that asks for these settings again."""
    names = {skill.folder.resolve(): skill.label for skill in offer.skills}
    one, two = (names.get(folder, str(folder)) for folder in settings.skills)
    task, limits, model = settings.task, settings.limits, settings.model
    offered = next((it for it in offer.tasks if it.id == task), None)
    parts = settings.problems or tuple(it.id for it in (offered.parts if offered else ()))
    kind = offered.kind if offered else None
    # Bugs and problems without names are only asked for to measure them.
    is_alone = only is not None or (kind in CAN_BE_MEASURED and not settings.problems)
    known = model_id(model) in {model_id(it) for it in offer.models}
    typed = OTHER if model.key_variable else LOCAL
    return {
        **first_values(offer),
        "skill_a": [one],
        "skill_b": [two],
        "task": [task],
        "part": [f"{task}/{name}" for name in parts] + _first_parts(offer, other_than=task),
        "runs": [str(settings.runs)],
        "only": ([task] if is_alone else []) + _measured_first(offer, other_than=task),
        "model": [STAND_IN if made_up else model_id(model) if known else typed],
        "thinking": [model.thinking or ""],
        "total": [f"{limits.total_usd:g}"],
        "per_review": [f"{limits.review_usd:g}"],
        "minutes": [f"{limits.review_minutes:g}"],
        **({} if made_up or known else _model_fields(model)),
    }


def _model_fields(model: Model) -> Values:
    if not model.key_variable:
        return {
            "local_address": [model.address],
            "local_name": [model.name],
            "context": [str(model.context)],
        }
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
        if task.missing:
            return {"task": task.id}  # Loading it says so again.
        if task.kind is Kind.DESIGNS:
            return {"task": task.id, "briefs": self._ticked(task, "brief")}
        if task.kind in CAN_BE_MEASURED:
            names = self._ticked(task, "bug" if task.kind is Kind.FIXES else "problem")
            # Without names, the results say which ones leave room for a skill.
            is_measuring = task.id in self._values.get("only", ()) and len(names) == len(task.parts)
            return {"task": task.id, "problems": [] if is_measuring else names}
        return {"task": task.id}

    def _ticked(self, task: OfferedTask, part: str) -> list[str]:
        ticked = self._values.get("part", ())
        names = [it.id for it in task.parts if f"{task.id}/{it.id}" in ticked]
        if not names:
            self.errors["part"] = f"Tick at least one {part}."
        return names

    def model(self) -> dict[str, Any]:
        wanted, thinking = first(self._values, "model"), first(self._values, "thinking")
        if thinking and thinking not in THINKING:
            self.errors["thinking"] = "Choose how much the model thinks."
        if wanted == OTHER:
            return self._other_model(thinking)
        if wanted == LOCAL:
            return self._local_model(thinking)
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
        if model.is_local and not any(prices.values()):
            self.errors.setdefault("address", FREE_HERE)
        return _table(model, thinking, prices)

    def _local_model(self, thinking: str) -> dict[str, Any]:
        address, name = first(self._values, "local_address"), first(self._values, "local_name")
        context = self.whole_number("context")
        try:
            if not address.startswith("http://"):
                raise UserError(NOT_HERE)
            # It lets plain http:// through only for this computer.
            check_address(address)
        except UserError as error:
            self.errors["local_address"] = str(error).replace("model.address", "The address")
        if not name:
            self.errors["local_name"] = "Type the name that the program uses for this model."
        try:
            check_context(context)
        except UserError as error:
            said = str(error).replace("model.context", "This")
            self.errors.setdefault("context", said)
        model = Model(address, name, "", "x-api-key", FREE, context=context)
        return _table(model, thinking, asdict(FREE))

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
        "context": model.context or "",
    }
    return {"model": about, "prices": dict(prices)}
