from __future__ import annotations

import json
import math
import re
from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass
from typing import Any, Literal

from openskillsbench.model import Call, Outcome, PlannedReview, Score, Setup, Skill, Task
from openskillsbench.runs import Run

CLEAR_GAP = 1.5
LOADED_SHARE = 0.8

Verdict = Literal["more", "fewer", "too close to call"]


@dataclass(frozen=True, slots=True)
class SkillUse:
    loaded: bool
    built_in: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Review:
    planned: PlannedReview
    outcome: Outcome
    seconds: float
    calls: tuple[Call, ...]
    score: Score
    use: SkillUse

    @property
    def cost_usd(self) -> float:
        return sum(call.cost_usd for call in self.calls)

    @property
    def tokens(self) -> int:
        return sum(call.usage.total for call in self.calls)


@dataclass(frozen=True, slots=True)
class SetupResult:
    setup: Setup
    reviews: tuple[Review, ...]

    @property
    def name(self) -> str:
        return self.setup.label if self.setup.skill else "no skill"

    @property
    def bugs(self) -> tuple[int, ...]:
        return tuple(len(review.score.bugs_found) for review in self.reviews)

    @property
    def bugs_per_review(self) -> float | None:
        return _average(self.bugs)

    @property
    def false_alarms(self) -> float | None:
        return _average(len(review.score.unmatched) for review in self.reviews)

    @property
    def cost_usd(self) -> float | None:
        return _average(review.cost_usd for review in self.reviews)

    @property
    def cost_per_bug(self) -> float | None:
        if not sum(self.bugs):
            return None
        return sum(review.cost_usd for review in self.reviews) / sum(self.bugs)

    @property
    def seconds(self) -> float | None:
        return _average(review.seconds for review in self.reviews)

    @property
    def tokens(self) -> float | None:
        return _average(review.tokens for review in self.reviews)

    @property
    def loaded(self) -> int:
        return sum(review.use.loaded for review in self.reviews)

    @property
    def used_built_in(self) -> int:
        return sum(bool(review.use.built_in) for review in self.reviews)

    @property
    def stopped(self) -> int:
        return sum(review.outcome is not Outcome.FINISHED for review in self.reviews)

    def found(self, bug: str) -> int:
        return sum(bug in review.score.bugs_found for review in self.reviews)


@dataclass(frozen=True, slots=True)
class Gap:
    first: SetupResult
    second: SetupResult
    difference: float
    verdict: Verdict


@dataclass(frozen=True, slots=True)
class Comparison:
    run: Run
    task: Task
    results: tuple[SetupResult, ...]
    spent_usd: float

    @property
    def runs(self) -> int:
        return self.run.settings.runs

    @property
    def reviews(self) -> tuple[Review, ...]:
        done = (review for result in self.results for review in result.reviews)
        return tuple(sorted(done, key=lambda review: review.planned.number))

    def label(self, review: Review) -> str:
        return next(r.setup.label for r in self.results if r.setup.id == review.planned.setup)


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


def _average(values: Iterable[float]) -> float | None:
    numbers = tuple(values)
    return sum(numbers) / len(numbers) if numbers else None


def by_setup(setups: Iterable[Setup], reviews: Iterable[Review]) -> tuple[SetupResult, ...]:
    done = tuple(reviews)
    return tuple(
        SetupResult(setup, tuple(review for review in done if review.planned.setup == setup.id))
        for setup in setups
    )


def gaps(results: tuple[SetupResult, ...], runs: int) -> tuple[Gap, ...]:
    if any(len(result.reviews) < runs for result in results):
        return ()
    none, a, b = results
    return tuple(_gap(first, second, runs) for first, second in ((a, none), (b, none), (a, b)))


def _gap(first: SetupResult, second: SetupResult, runs: int) -> Gap:
    extra = sum(first.bugs) - sum(second.bugs)
    verdict: Verdict = "too close to call"
    if abs(extra) >= CLEAR_GAP * runs:
        verdict = "more" if extra > 0 else "fewer"
    return Gap(first, second, extra / runs, verdict)


def answer(results: tuple[SetupResult, ...], runs: int) -> tuple[str, ...]:
    found = gaps(results, runs)
    if not found:
        return ()
    none, a, b = results
    unclear = [gap for gap in found if gap.verdict == "too close to call"]
    if len(unclear) == len(found):
        first = f"{a.name}, {b.name} and no skill are too close to call on bugs found."
        return (f"On this task, {first}", _cost_sentence(none, a, b))
    sentences = (f"On this task, {_clear_part(found)}.", _cost_sentence(none, a, b))
    if not unclear:
        return sentences
    pairs = [f"{gap.first.name} and {gap.second.name}" for gap in unclear]
    close = f"On bugs found, {pairs[0]} are too close to call"
    return (*sentences, ", and so are ".join((close, *pairs[1:])) + ".")


def _clear_part(found: tuple[Gap, ...]) -> str:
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
        return " and ".join(ahead) + " each found more bugs than no skill"
    ordered = sorted(ahead.items(), key=lambda item: -len(item[1]))
    parts = [f"{name} found more bugs than {' or '.join(others)}" for name, others in ordered]
    if behind:
        each = "each " if len(behind) == 2 else ""
        parts.append(f"{' and '.join(behind)} {each}found fewer bugs than no skill")
    return ", and ".join(parts)


def _cost_sentence(none: SetupResult, a: SetupResult, b: SetupResult) -> str:
    return f"Per review, {_against(a, none)}; {_against(b, none)}."


def _against(skill: SetupResult, none: SetupResult) -> str:
    extra = (skill.cost_usd or 0) - (none.cost_usd or 0)
    cost = "cost the same as no skill"
    if money(skill.cost_usd or 0) != money(none.cost_usd or 0):
        cost = f"cost {money(abs(extra))} {'more' if extra > 0 else 'less'} than no skill"
    mine, theirs = f"{skill.false_alarms or 0:.1f}", f"{none.false_alarms or 0:.1f}"
    if mine == theirs:
        return f"{skill.name} {cost} and raised as many false alarms ({mine})"
    word = "more" if float(mine) > float(theirs) else "fewer"
    return f"{skill.name} {cost} and raised {word} false alarms ({mine} against {theirs})"


def warnings(results: tuple[SetupResult, ...]) -> tuple[str, ...]:
    unloaded = (
        f"{result.name} loaded in only {result.loaded} of {len(result.reviews)} runs, "
        f"so its result is {'partly ' if result.loaded else ''}the no-skill result."
        for result in results
        if result.setup.skill and result.loaded < LOADED_SHARE * len(result.reviews)
    )
    cut_short = (
        f"With {result.name}, a limit stopped {result.stopped} of {len(result.reviews)} reviews, "
        "so they may have found fewer bugs than they could."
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


def skill_use(transcript: Iterable[bytes], skill: Skill | None) -> SkillUse:
    offered: set[str] = set()
    asked: set[str] = set()
    opened = False
    for event in _objects(transcript):
        if event.get("subtype") == "init" and isinstance(event.get("skills"), list):
            offered |= {name for name in event["skills"] if isinstance(name, str)}
        for tool, given in _tool_uses(event):
            if tool == "Skill" and isinstance(given.get("skill"), str):
                asked.add(given["skill"])
            opened = opened or (skill is not None and _opens(tool, given, skill.name))
    own = {skill.name} if skill else set()
    return SkillUse(opened or bool(asked & own), tuple(sorted((asked & offered) - own)))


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


def _opens(tool: str, given: dict[str, Any], skill: str) -> bool:
    text = {"Read": given.get("file_path"), "Bash": given.get("command")}.get(tool)
    if not isinstance(text, str) or "SKILL.md" not in text:
        return False
    return re.search(rf"skills/{re.escape(skill)}(?![a-z0-9-])", text) is not None


def to_json(found: Comparison) -> dict[str, Any]:
    run = found.run
    return {
        "schema": 1,
        "run": run.id,
        "created": run.created,
        "stand_in": run.stand_in,
        "task": {
            "id": found.task.id,
            "title": found.task.title,
            "fingerprint": found.task.fingerprint,
        },
        "model": {"name": run.settings.model.name, "address": run.settings.model.address},
        "claude_code": run.claude_code,
        "reviews_planned": len(run.plan),
        "reviews_finished": len(found.reviews),
        "total_spent_usd": found.spent_usd,
        "clear_gap": CLEAR_GAP,
        "answer": answer(found.results, found.runs),
        "gaps": [
            {
                "first": gap.first.setup.id,
                "second": gap.second.setup.id,
                "difference": gap.difference,
                "verdict": gap.verdict,
            }
            for gap in gaps(found.results, found.runs)
        ],
        "setups": [_setup_json(found, result) for result in found.results],
        "reviews": [_review_json(review) for review in found.reviews],
    }


def _setup_json(found: Comparison, result: SetupResult) -> dict[str, Any]:
    skill = result.setup.skill
    return {
        "id": result.setup.id,
        "label": result.setup.label,
        "skill": skill and {"name": skill.name, "fingerprint": skill.fingerprint},
        "reviews": len(result.reviews),
        "bugs_found": result.bugs,
        "bugs_per_review": result.bugs_per_review,
        "runs_that_found": {bug.id: result.found(bug.id) for bug in found.task.bugs},
        "false_alarms_per_review": result.false_alarms,
        "runs_skill_loaded": result.loaded if skill else None,
        "runs_used_built_in_skill": result.used_built_in,
        "cost_per_review_usd": result.cost_usd,
        "cost_per_bug_usd": result.cost_per_bug,
        "seconds_per_review": result.seconds,
        "tokens_per_review": result.tokens,
    }


def _review_json(review: Review) -> dict[str, Any]:
    return {
        **asdict(review.planned),
        "outcome": review.outcome,
        "seconds": review.seconds,
        "cost_usd": review.cost_usd,
        "calls": [asdict(call) for call in review.calls],
        "score": asdict(review.score),
        "bugs_found": sorted(review.score.bugs_found),
        "skill_loaded": review.use.loaded,
        "built_in_skills_used": review.use.built_in,
    }
