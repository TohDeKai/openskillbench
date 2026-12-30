"""The parts of the results page that every kind of task shares.

The top gives the answer, with one lane for each setup. Everything below it is the evidence.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
from html import escape
from pathlib import Path
from typing import Any

from openskillsbench.look import (
    FONT_RULE,
    LOGO,
    LOOK,
    TAB_ICON,
    alert_box,
    icon,
    look_switch,
)
from openskillsbench.model import Outcome
from openskillsbench.results import Comparison, Gap, Review, SetupResult, duration, money

CSS = (Path(__file__).parent / "results.css").read_text()
# A page without this mark was made with an older look, and can be made again.
MARK = '<meta name="generator" content="openskillsbench, look 5">'
OUTCOMES = {
    Outcome.FINISHED: "Finished",
    Outcome.TIME_LIMIT: "Stopped at the time limit",
    Outcome.SPENDING_LIMIT: "Stopped at the spending limit",
    Outcome.LENGTH_LIMIT: "Stopped because its answers were too long",
    Outcome.ERROR: "Failed",
}
COLOUR = {"more": "good", "fewer": "bad", "too close to call": "open"}
SIGNS = {
    "more": '<path d="M12 19V5M5.5 11.5 12 5l6.5 6.5"/>',
    "fewer": '<path d="M12 5v14M5.5 12.5 12 19l6.5-6.5"/>',
    "too close to call": '<path d="M5 9h14M5 15h14"/>',
}


@dataclass(frozen=True, slots=True)
class Lane:
    """One setup in the answer. The words are HTML, apart from the name."""

    result: SetupResult[Any]
    figure: str
    of: str
    each: str
    # Where it stands from left to right, from 0 to 1. All lanes share this scale.
    at: float
    # What to draw there instead of a bar.
    plot: str = ""


@dataclass(frozen=True, slots=True)
class Top:
    """What a reader sees first: the answer in a sentence, and then the lanes if there are any."""

    head: str
    lanes: str = ""


def has_new_look(file: Path) -> bool:
    return MARK in file.read_text("utf-8", "replace")


def text(value: object) -> str:
    return escape(str(value))


def raw(value: object) -> str:
    return f"<bdi>{text(value)}</bdi>"


def count(number: int, thing: str, things: str = "") -> str:
    return f"{number:,} {thing if number == 1 else things or f'{thing}s'}"


def in_lanes[R: SetupResult[Any]](page: Comparison[Any, R]) -> tuple[R, ...]:
    """The two skills and then no skill: the order of the lanes on every page."""
    none, *skills = page.results
    return (*skills, none)


def document(page: Comparison[Any, Any], top: Top, facts: str, parts: Iterable[str]) -> str:
    a, b = (result.setup.label for result in page.results[1:])
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline';
{FONT_RULE}; img-src data:">
<meta name="viewport" content="width=device-width, initial-scale=1">{MARK}
<title>{text(a)} or {text(b)}? openskillsbench</title>{TAB_ICON}
<style>{LOOK}{CSS}</style>
</head>
<body>
<header class="menu"><span class="logo" role="img" aria-label="openskillsbench">{LOGO}</span>
{look_switch()}</header>{_stand_in(page)}
<main class="in"><div class="split"><div>{top.head}</div>{facts}</div>
{top.lanes}{"".join(parts)}</main>
</body>
</html>
"""


def _stand_in(page: Comparison[Any, Any]) -> str:
    if not page.run.stand_in:
        return ""
    said = alert_box(
        "These numbers are made up.",
        "No real model was used and nothing was spent. This page only shows that the comparison "
        "works.",
    )
    return f'<aside class="alert"><div class="in">{said}</div></aside>'


def notice(heading: str, body: str) -> Top:
    """The top of a page that has no answer yet."""
    return Top(f'<h1>{heading}</h1><p class="lead">{body}</p>')


def headline(sentence: str) -> str:
    """Most skills have a hyphen in their name, and a line must not break there."""
    words = (
        f'<span class="whole">{text(word)}</span>' if "-" in word else text(word)
        for word in sentence.split()
    )
    return f"<h1>{' '.join(words)}</h1>"


def answer[R: SetupResult[Any]](
    sentence: str,
    notes: Iterable[str],
    lanes: Sequence[Lane],
    gaps: Sequence[Gap[R]],
    calls: Callable[[Gap[R]], tuple[str, str]],
) -> Top:
    """`calls` gives the words for a gap, and what it rests on."""
    said = "".join(f'<p class="lead">{text(note)}</p>' for note in notes)
    against_none, between = gaps[:2], gaps[2]
    a, b, none = lanes
    shown = "".join(
        _lane(lane, none, _call(gap, calls)) for lane, gap in zip((a, b), against_none, strict=True)
    )
    names = f"{text(between.first.setup.label)} against {text(between.second.setup.label)}"
    words, why = calls(between)
    body = f"""<div class="lanes" style="--none:{none.at:.2%}">{shown}{_lane(none, none, "")}
<div class="between"><p><strong>{names}</strong><br>{why}</p>
{_verdict(between, words)}</div></div>"""
    return Top(headline(sentence) + said, body)


def _call[R: SetupResult[Any]](gap: Gap[R], calls: Callable[[Gap[R]], tuple[str, str]]) -> str:
    words, why = calls(gap)
    return _verdict(gap, words, f"\n<span>Against no skill: {why[0].lower()}{why[1:]}</span>")


def _verdict(gap: Gap[Any], words: str, why: str = "") -> str:
    """The words always stand beside the colour and the sign, which some people cannot see."""
    sign = icon(SIGNS[gap.verdict])
    return f'<p class="call {COLOUR[gap.verdict]}">{sign}<strong>{words}</strong>{why}</p>'


def _lane(lane: Lane, none: Lane, call: str) -> str:
    result, name = lane.result, f"lane-{lane.result.setup.id}"
    extra = (result.cost_usd or 0) - (none.result.cost_usd or 0)
    against = ""
    if call:
        is_same = money(result.cost_usd or 0) == money(none.result.cost_usd or 0)
        more = f"{money(abs(extra))} {'more' if extra > 0 else 'less'} than no skill"
        against = "<br>The same as no skill" if is_same else f"<br>{more}"
    last = call or '<p class="base">What both skills are measured against.</p>'
    return f"""<section class="lane{"" if call else " none"}" aria-labelledby="{name}">
<h2 class="name" id="{name}">{text(result.setup.label)}</h2>
<p class="score"><span class="big">{lane.figure}</span> {lane.of}</p>
<div class="plot">{lane.plot or _bar(lane)}</div>
<p class="cost"><strong>{money(result.cost_usd or 0)}</strong> {lane.each}{against}</p>
{last}</section>"""


def _bar(lane: Lane) -> str:
    """The figure as a length. It is already there in words, so it is not read aloud."""
    return f'<span class="track" aria-hidden="true"><i style="width:{lane.at:.2%}"></i></span>'


def facts(page: Comparison[Any, Any], task: str, things: str, planned: int) -> str:
    model = page.run.settings.model
    thinking = f", {model.thinking} thinking" if model.thinking else ""
    made = datetime.fromisoformat(page.run.created)
    cost = "of made-up cost in total" if page.run.stand_in else "in total"
    shown = (
        ("Task", text(task)),
        ("Model", f"{text(model.name)}{thinking}"),
        ("Finished", f"{len(page.reviews)} of {planned} {things}, {made.day} {made:%B %Y}"),
        ("Spent", f"{money(page.spent_usd)} {cost}, with tries that did not finish"),
    )
    items = "".join(f"<div><dt>{name}</dt><dd>{value}</dd></div>" for name, value in shown)
    return f'<dl class="facts side">{items}</dl>'


def section(name: str, heading: str, body: str, say: str = "", *, is_wide: bool = False) -> str:
    """The heading stands to the left of what it is about, or above it if that needs the width."""
    said = f'<p class="say">{say}</p>' if say else ""
    kind = "wide" if is_wide else "part"
    return f"""<section class="{kind}" aria-labelledby="{name}">
<div class="about"><h2 id="{name}">{heading}</h2>{said}</div><div>{body}</div></section>"""


def fold(name: str, heading: str, hint: str, body: str, tag: str = "h2") -> str:
    """A part that few people need. Its heading says what is in it."""
    return f"""<details class="fold" id="{name}"><summary><{tag}>{heading}</{tag}>
<span>{hint}</span></summary>{body}</details>"""


def table(caption: str, head: Sequence[str], rows: Iterable[Sequence[str]], kind: str) -> str:
    top = "".join(f'<th scope="col" role="columnheader">{cell}</th>' for cell in head)
    body = "".join(
        f'<tr role="row"><th scope="row" role="rowheader">{first}</th>'
        + "".join(
            f'<td role="cell" data-label="{label}">{cell}</td>'
            for label, cell in zip(head[1:], cells, strict=True)
        )
        + "</tr>"
        for first, *cells in rows
    )
    return f"""<table role="table" class="{kind}"><caption>{caption}</caption>
<thead role="rowgroup"><tr role="row">{top}</tr></thead>
<tbody role="rowgroup">{body}</tbody></table>"""


def figures(review: Review[Any], *results: str) -> str:
    has_skill = review.planned.setup != "none"
    shown = (
        OUTCOMES[review.outcome],
        *(("Told to go on",) if review.told_to_go_on else ()),
        *results,
        count(review.tokens, "token"),
        money(review.cost_usd),
        duration(review.seconds),
        *(("Skill loaded" if review.loaded_skill else "Skill did not load",) if has_skill else ()),
    )
    return "".join(f"<span>{figure}</span>" for figure in shown)


def how_to_read(page: Comparison[Any, Any], key: Iterable[str], more: Iterable[str]) -> str:
    """The rules that can change how you see the answer stay open. The others are a click away."""
    first = "".join(f"<li>{item}</li>" for item in key)
    rest = "".join(f"<li>{item}</li>" for item in (*more, *_facts(page)))
    measured = fold(
        "measured",
        "How it was measured",
        "The sandbox, the prices and the versions",
        f'<ul class="rules">{rest}</ul>',
        "h3",
    )
    return section("how", "How to read this", f'<ul class="rules">{first}</ul>{measured}')


def _facts(page: Comparison[Any, Any]) -> Iterator[str]:
    run, model = page.run, page.run.settings.model
    if any(review.told_to_go_on is not None for review in page.reviews):
        yield (
            "Nobody answers the agent’s questions. If it stops before its answer is saved, it is "
            "told once that nobody can answer, and to finish. Every setup gets the same words, "
            "and what follows counts in its cost and time. A skill that works by asking you "
            "things may do better in real work."
        )
    used = ", ".join(
        f"{text(result.setup.label)}: {result.used_built_in} of {len(result.reviews)} runs"
        for result in page.results
    )
    yield f"Claude Code’s own built-in skills stay on in every setup. Runs that used one: {used}."
    asked = Counter(call.asked_for for review in page.reviews for call in review.calls)
    asked.pop(model.name, None)
    others = ", ".join(f"{raw(name)} ({count(n, 'call')})" for name, n in asked.items())
    yield f"Calls that asked for another model than {text(model.name)}: {others or 'none'}."
    yield f"The model’s address is {text(model.address)}."
    if model.thinking:
        yield (
            f"The model was asked to think at the level “{model.thinking}” in every setup. With "
            "another level, the result could be another one."
        )
    for prices in run.prices_used:
        each = ", ".join(f"{k.replace('_', ' ')} {v:g}" for k, v in asdict(prices).items())
        yield f"Prices in US dollars per million tokens: {each}."
    if len(run.prices_used) > 1:
        yield "The prices changed during this run. Each call is counted at the price set then."
    yield "Average costs leave out tries that failed. The total under the answer includes them."
    prints = (f"{text(s.label)} {s.skill.fingerprint[:12]}" for s in run.setups if s.skill)
    yield (
        f"Claude Code {text(run.claude_code)}. Fingerprints: {', '.join(prints)}, "
        f"task {run.task_fingerprint[:12]}. "
        f"Sandbox image {text(', '.join(run.image_ids))}. Run {text(run.id)}."
    )
