"""What the results of every kind of task share."""

from __future__ import annotations

import json
import math
from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

from openskillsbench.model import Call, Outcome, PlannedReview, Setup, Skill
from openskillsbench.runs import Run, SavedReview, read_calls

Verdict = Literal["more", "fewer", "too close to call"]


@dataclass(frozen=True, slots=True)
class Review[S]:
    planned: PlannedReview
    outcome: Outcome
    seconds: float
    calls: tuple[Call, ...]
    score: S
    built_in_skills: tuple[str, ...]
    told_to_go_on: bool | None = None
    # Where the answer of this try is saved.
    folder: Path | None = None

    @property
    def loaded_skill(self) -> bool:
        return any(call.has_skill for call in self.calls)

    @property
    def cost_usd(self) -> float:
        return sum(call.cost_usd for call in self.calls)

    @property
    def tokens(self) -> int:
        return sum(call.usage.total for call in self.calls)


@dataclass(frozen=True, slots=True)
class SetupResult[S]:
    setup: Setup
    reviews: tuple[Review[S], ...]

    @property
    def name(self) -> str:
        return self.setup.label if self.setup.skill else "no skill"

    @property
    def cost_usd(self) -> float | None:
        return average(review.cost_usd for review in self.reviews)

    @property
    def seconds(self) -> float | None:
        return average(review.seconds for review in self.reviews)

    @property
    def tokens(self) -> float | None:
        return average(review.tokens for review in self.reviews)

    @property
    def loaded(self) -> int:
        return sum(review.loaded_skill for review in self.reviews)

    @property
    def used_built_in(self) -> int:
        return sum(bool(review.built_in_skills) for review in self.reviews)

    @property
    def stopped(self) -> int:
        return sum(review.outcome is not Outcome.FINISHED for review in self.reviews)

    @property
    def told_to_go_on(self) -> int | None:
        told = [review.told_to_go_on for review in self.reviews]
        return None if None in told else sum(map(bool, told))


@dataclass(frozen=True, slots=True)
class Gap[R: SetupResult[Any]]:
    first: R
    second: R
    difference: float
    verdict: Verdict


@dataclass(frozen=True, slots=True)
class Comparison[T, R: SetupResult[Any]]:
    run: Run
    task: T
    results: tuple[R, ...]
    spent_usd: float

    @property
    def runs(self) -> int:
        return self.run.settings.runs

    @property
    def reviews(self) -> tuple[Review[Any], ...]:
        done = (review for result in self.results for review in result.reviews)
        return tuple(sorted(done, key=lambda review: review.planned.number))

    def label(self, review: Review[Any]) -> str:
        return next(r.setup.label for r in self.results if r.setup.id == review.planned.setup)


@dataclass(frozen=True, slots=True)
class Words:
    """How the sentences about one kind of task are worded."""

    where: str
    more: str
    fewer: str
    measure: str
    cut_short: str


def make_setups(skills: tuple[Skill, Skill]) -> tuple[Setup, ...]:
    a, b = skills
    labels = (a.name, b.name)
    if a.name == b.name:
        extras = (
            (a.folder.parent.name, b.folder.parent.name),
            (a.folder.name, b.folder.name),
            ("A", "B"),
        )
        extra = next(pair for pair in extras if pair[0] != pair[1])
        labels = (f"{a.name} ({extra[0]})", f"{b.name} ({extra[1]})")
    return (Setup("none", "No skill", None), Setup("a", labels[0], a), Setup("b", labels[1], b))


def read_review[S](run: Run, saved: SavedReview, score: S) -> Review[S]:
    setup = next(setup for setup in run.setups if setup.id == saved.planned.setup)
    with (saved.folder / "transcript.jsonl").open("rb") as transcript:
        built_in = built_in_skills(transcript, setup.skill)
    calls = read_calls(saved.folder)
    about = (saved.planned, saved.outcome, saved.seconds, calls, score, built_in)
    return Review(*about, saved.told_to_go_on, saved.folder)


def average(values: Iterable[float]) -> float | None:
    numbers = tuple(values)
    return sum(numbers) / len(numbers) if numbers else None


def of_setup[S](setup: Setup, reviews: Iterable[Review[S]]) -> tuple[Review[S], ...]:
    return tuple(review for review in reviews if review.planned.setup == setup.id)


def pairs[R: SetupResult[Any]](results: tuple[R, ...]) -> tuple[tuple[R, R], ...]:
    none, a, b = results
    return ((a, none), (b, none), (a, b))


def answer[R: SetupResult[Any]](
    found: tuple[Gap[R], ...], words: Words, costs: str
) -> tuple[str, ...]:
    """Say who did better, from the gaps between the pairs in the order that `pairs` gives."""
    if not found:
        return ()
    unclear = [gap for gap in found if gap.verdict == "too close to call"]
    if len(unclear) == len(found):
        a, b = found[0].first.name, found[1].first.name
        return (
            f"{words.where}, {a}, {b} and no skill are too close to call on {words.measure}.",
            costs,
        )
    sentences = (f"{words.where}, {_clear_part(found, words)}.", costs)
    if not unclear:
        return sentences
    names = [f"{gap.first.name} and {gap.second.name}" for gap in unclear]
    close = f"On {words.measure}, {names[0]} are too close to call"
    return (*sentences, ", and so are ".join((close, *names[1:])) + ".")


def _clear_part[R: SetupResult[Any]](found: tuple[Gap[R], ...], words: Words) -> str:
    a_none, b_none, a_b = found
    beaten: dict[str, list[str]] = {a_none.first.name: [], b_none.first.name: []}
    if a_b.verdict != "too close to call":
        better, worse = a_b.first, a_b.second
        if a_b.verdict == "fewer":
            better, worse = worse, better
        beaten[better.name].append(worse.name)
    behind = []
    for gap in (a_none, b_none):
        if gap.verdict == "more":
            beaten[gap.first.name].append("no skill")
        elif gap.verdict == "fewer":
            behind.append(gap.first.name)
    ahead = {name: others for name, others in beaten.items() if others}
    if len(ahead) == 2 and all(others == ["no skill"] for others in ahead.values()):
        return " and ".join(ahead) + f" each {words.more} than no skill"
    ordered = sorted(ahead.items(), key=lambda item: -len(item[1]))
    parts = [f"{name} {words.more} than {' or '.join(others)}" for name, others in ordered]
    if behind:
        each = "each " if len(behind) == 2 else ""
        parts.append(f"{' and '.join(behind)} {each}{words.fewer} than no skill")
    return ", and ".join(parts)


def cost_against(skill: SetupResult[Any], none: SetupResult[Any]) -> str:
    extra = (skill.cost_usd or 0) - (none.cost_usd or 0)
    if money(skill.cost_usd or 0) == money(none.cost_usd or 0):
        return f"{skill.name} cost the same as no skill"
    return f"{skill.name} cost {money(abs(extra))} {'more' if extra > 0 else 'less'} than no skill"


def warnings[R: SetupResult[Any]](results: tuple[R, ...], words: Words) -> tuple[str, ...]:
    unloaded = (
        f"{result.name} loaded in only {result.loaded} of {len(result.reviews)} runs, "
        f"so its result is {'partly ' if result.loaded else ''}the no-skill result."
        for result in results
        if result.setup.skill and result.loaded < len(result.reviews)
    )
    cut_short = (
        f"With {result.name}, a limit stopped {result.stopped} of {len(result.reviews)} "
        f"{words.cut_short}."
        for result in results
        if result.stopped
    )
    return (*unloaded, *cut_short)


def money(dollars: float) -> str:
    if dollars <= 0:
        return "$0"
    places = 2 if dollars >= 0.1 else 1 - math.floor(math.log10(dollars))
    return f"${dollars:,.{places}f}"


def duration(seconds: float) -> str:
    return f"{seconds:.1f} sec" if seconds < 60 else f"{seconds / 60:.1f} min"


def built_in_skills(transcript: Iterable[bytes], skill: Skill | None) -> tuple[str, ...]:
    """Claude Code's own skills that the model chose to load."""
    offered: set[str] = set()
    asked: set[str] = set()
    for event in _objects(transcript):
        if event.get("subtype") == "init" and isinstance(event.get("skills"), list):
            offered |= {name for name in event["skills"] if isinstance(name, str)}
        for tool, given in _tool_uses(event):
            if tool == "Skill" and isinstance(given.get("skill"), str):
                asked.add(given["skill"])
    own = {skill.name} if skill else set()
    return tuple(sorted((asked & offered) - own))


def _objects(lines: Iterable[bytes]) -> Iterator[dict[str, Any]]:
    for line in lines:
        try:
            event = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if isinstance(event, dict):
            yield event


def _tool_uses(event: dict[str, Any]) -> Iterator[tuple[str, dict[str, Any]]]:
    message = event.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    for block in content if isinstance(content, list) else ():
        if not isinstance(block, dict) or block.get("type") != "tool_use":
            continue
        name, given = block.get("name"), block.get("input")
        if isinstance(name, str) and isinstance(given, dict):
            yield name, given


def run_json(page: Comparison[Any, Any]) -> dict[str, Any]:
    run = page.run
    return {
        "schema": 1,
        "run": run.id,
        "created": run.created,
        "stand_in": run.stand_in,
        "task": {
            "id": page.task.id,
            "title": page.task.title,
            "fingerprint": page.task.fingerprint,
        },
        "model": {
            "name": run.settings.model.name,
            "address": run.settings.model.address,
            "thinking": run.settings.model.thinking,
        },
        "claude_code": run.claude_code,
        "reviews_planned": len(run.plan),
        "reviews_finished": len(page.reviews),
        "total_spent_usd": page.spent_usd,
    }


def gap_json(gap: Gap[Any]) -> dict[str, Any]:
    return {
        "first": gap.first.setup.id,
        "second": gap.second.setup.id,
        "difference": gap.difference,
        "verdict": gap.verdict,
    }


def setup_json(result: SetupResult[Any]) -> dict[str, Any]:
    skill = result.setup.skill
    return {
        "id": result.setup.id,
        "label": result.setup.label,
        "skill": skill and {"name": skill.name, "fingerprint": skill.fingerprint},
        "reviews": len(result.reviews),
        "runs_skill_loaded": result.loaded if skill else None,
        "runs_used_built_in_skill": result.used_built_in,
        "runs_told_to_go_on": result.told_to_go_on,
        "cost_per_review_usd": result.cost_usd,
        "seconds_per_review": result.seconds,
        "tokens_per_review": result.tokens,
    }


def review_json(review: Review[Any]) -> dict[str, Any]:
    return {
        **asdict(review.planned),
        "outcome": review.outcome,
        "seconds": review.seconds,
        "cost_usd": review.cost_usd,
        "calls": [asdict(call) for call in review.calls],
        "score": asdict(review.score),
        "skill_loaded": review.loaded_skill,
        "built_in_skills_used": review.built_in_skills,
        "told_to_go_on": review.told_to_go_on,
    }
