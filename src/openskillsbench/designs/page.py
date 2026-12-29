"""The results page about designs. It names no makers until the blind choices are done."""

from __future__ import annotations

import base64
from collections.abc import Callable, Iterator
from urllib.parse import quote

from openskillsbench import to_type
from openskillsbench.designs import live
from openskillsbench.designs.choices import Entry, Round, judge_command
from openskillsbench.designs.summary import (
    WORDS,
    DesignComparison,
    DesignResult,
    design_answer,
    fewest_rounds,
    gaps,
)
from openskillsbench.model import Look
from openskillsbench.page import (
    Lane,
    Row,
    answer,
    count,
    document,
    facts,
    figures,
    fold,
    how_to_read,
    in_lanes,
    loaded,
    notice,
    numbers,
    section,
    text,
    told_to_go_on,
)
from openskillsbench.results import Gap, Review, duration, warnings

CALLS = {
    "more": "Ranked higher",
    "fewer": "Ranked lower",
    "too close to call": "Too close to call",
}
FAULTS: tuple[Row[DesignResult], ...] = (
    ("Sideways scrolling on a phone", lambda r: r.sideways),
    ("Text that is hard to read", lambda r: r.faint),
    ("A script that fails", lambda r: r.broken),
    ("Files asked from outside", lambda r: r.reached_out),
    ("A page that could not be shown", lambda r: r.missing),
)
ORDINALS = {1: "1st", 2: "2nd", 3: "3rd"}


def to_html(page: DesignComparison) -> str:
    said = facts(
        page,
        f"{page.task.title}, {count(len(page.task.briefs), 'brief')}",
        "pages",
        len(page.run.plan),
    )
    if page.places is None:
        return document(page, _before(page), [said])
    parts = (_rounds, _numbers, _pages, _how_to_read)
    return document(page, _answer(page), [said, *(part(page) for part in parts)])


def _before(page: DesignComparison) -> str:
    """Say what comes next, and nothing that could sway the choices."""
    if len(page.reviews) < len(page.run.plan):
        return notice(
            "Not finished yet",
            f"{len(page.reviews)} of {len(page.run.plan)} pages are made. Go on with the "
            "comparison to do the rest. Then you can choose between them.",
        )
    return notice(
        "Your choice comes first",
        "All pages are made. Costs, checks and makers stay hidden here until you have chosen, so "
        "that they cannot sway you. To choose, open this run in the app, or type this:</p>"
        f'<p class="copy"><code>{text(judge_command(page.run))}</code>',
    )


def _answer(page: DesignComparison) -> str:
    notes = [*warnings(page.results, WORDS)]
    if len(page.rounds) < fewest_rounds():
        notes.insert(
            0,
            f"{count(len(page.rounds), 'round')} cannot give a clear answer, whoever wins. "
            f"It takes at least {fewest_rounds()}, and small differences take many more.",
        )

    def call(gap: Gap[DesignResult]) -> tuple[str, str]:
        won, lost, tied = page.tally(gap.first.setup.id, gap.second.setup.id)
        equal = f", {tied} equal" if tied else ""
        return CALLS[gap.verdict], f"Better in {count(won, 'round')}, worse in {lost}{equal}"

    lanes = [
        Lane(
            result,
            f"{page.first(result.setup.id)} of {len(page.rounds)}",
            "in first place",
            "per page",
        )
        for result in in_lanes(page)
    ]
    return answer(design_answer(page)[0], notes, lanes, gaps(page), call)


def _numbers(page: DesignComparison) -> str:
    rows: tuple[Row[DesignResult], ...] = (
        ("Time per page", lambda r: duration(r.seconds or 0)),
        ("Tokens per page", lambda r: f"{r.tokens:,.0f}"),
        ("Pages where the skill loaded", loaded),
        ("Pages where it had to be told to go on", told_to_go_on),
        ("Pages that a limit stopped", lambda r: f"{r.stopped} of {len(r.reviews)}"),
        *((f"Fault: {label[0].lower()}{label[1:]}", _of_all(show)) for label, show in _found(page)),
    )
    absent = [label.lower() for label, show in FAULTS if not any(map(show, page.results))]
    clean = f"Not found: {', '.join(absent)}." if absent else ""
    note = f"""<p class="quiet after-table">A computer looked for {len(FAULTS)} faults. They do not
count towards the answer, because a page can have none and still look poor. {clean}</p>"""
    body = numbers(in_lanes(page), "All pages", rows) + note
    return section("numbers", "The numbers", body)


def _found(page: DesignComparison) -> Iterator[Row[DesignResult]]:
    yield from (fault for fault in FAULTS if any(map(fault[1], page.results)))


def _of_all(show: Callable[[DesignResult], object]) -> Callable[[DesignResult], str]:
    return lambda result: f"{show(result)} of {len(result.reviews)}"


def _rounds(page: DesignComparison) -> str:
    order = {brief.id: number for number, brief in enumerate(page.task.briefs)}
    rounds = sorted(page.rounds, key=lambda it: (order[it.brief.id], it.run))
    shown = "".join(_round(page, one) for one in rounds)
    say = """Each picture shows what a laptop shows first. Click it for the whole page. The live
page is the real one: you can use it, but it cannot reach the internet."""
    fonts = "" if page.has_fonts else _no_fonts(page)
    return section("rounds", "Who made what", fonts + shown, say)


def _no_fonts(page: DesignComparison) -> str:
    again = text(to_type("report", str(page.run.folder)))
    return f"""<p class="say">Docker did not hand over the fonts, so for now the live pages use the
fonts of this computer. To add them, start Docker and type <code>{again}</code></p>"""


def _round(page: DesignComparison, one: Round) -> str:
    entries = {entry.setup: entry for entry in one.entries}
    shown = "".join(
        _entry(page, entries[result.setup.id], result.setup.label, one) for result in in_lanes(page)
    )
    again = f", run {one.run}" if page.runs > 1 else ""
    return f"""<article class="round"><h3>{text(one.brief.title)}{again}</h3>
<div class="gallery">{shown}</div></article>"""


def _entry(page: DesignComparison, entry: Entry, label: str, one: Round) -> str:
    place = ORDINALS[(page.places or {})[one.id][entry.setup]]
    caption = f"<b>{place}</b> {text(label)}"
    if not entry.look.shown:
        return f"""<figure><p class="blank">No page to show</p>
<figcaption>{caption}</figcaption></figure>"""
    small = base64.b64encode((entry.folder / "small.webp").read_bytes()).decode()
    whole = quote((entry.folder / "laptop.webp").relative_to(page.run.folder).as_posix())
    return f"""<figure><a href="{whole}"><img src="data:image/webp;base64,{small}" width="480"
height="300" alt="{text(one.brief.title)}, made with {text(label)}"></a>
<figcaption>{caption} {_live_link(entry.name, one.brief.title, label)}</figcaption></figure>"""


def _live_link(name: str, title: str, label: str) -> str:
    about = f"Open the live page: {text(title)}, made with {text(label)}"
    return (
        f'<a class="live" href="{live.address(name)}" aria-label="{about}">Open the live page</a>'
    )


def _pages(page: DesignComparison) -> str:
    titles = {brief.id: brief.title for brief in page.task.briefs}
    items = "".join(_made(page, review, titles[review.planned.problem]) for review in page.reviews)
    hint = f"{count(len(page.reviews), 'page')}, with the cost, time and faults of each"
    return fold("every", "Every page", hint, f'<div class="rows">{items}</div>')


def _made(page: DesignComparison, review: Review[Look], title: str) -> str:
    found = "".join(f"<li>{fault}</li>" for fault in _faults(review.score))
    opened = _live_link(review.planned.id, title, page.label(review))
    return f"""<details><summary><strong>{review.planned.number}.
{text(title)}, {text(page.label(review))}, run {review.planned.run}</strong>
{figures(review)}</summary>
<div class="inside">{f'<ul class="rules">{found}</ul>' if found else "<p>No faults found.</p>"}
{f"<p>{opened}</p>" if review.score.shown else ""}</div></details>"""


def _faults(look: Look) -> Iterator[str]:
    if not look.shown:
        yield "There was no page, or it froze the browser."
    if look.sideways:
        yield "It scrolls sideways on a phone 375 pixels wide."
    if look.faint:
        yield f"{count(look.faint, 'piece')} of text have too little contrast (WCAG AA)."
    if look.errors:
        yield f"{count(look.errors, 'script error')}."
    if look.outside:
        yield f"It asked for {count(look.outside, 'file')} from outside, which did not load."


def _how_to_read(page: DesignComparison) -> str:
    key = (
        "This is your taste, on these briefs and with one model. Designers often disagree with "
        "each other, so someone else may rank them another way.",
        "A gap counts only if chance alone would give one as big less than 1 time in 60. Three "
        "pairs are compared, so the chance of any wrong call is under 5%. Equal places are left "
        "out of that sum.",
        "The agent had no internet: no web fonts, photos or libraries. A skill that leans on "
        "those may do better in real work.",
    )
    return how_to_read(page, key, _more_rules(page))


def _more_rules(page: DesignComparison) -> Iterator[str]:
    yield (
        "You ranked the pages without knowing their makers. Two pages can share a place, and a "
        "page that could not be shown comes last."
    )
    if page.runs > 1:
        yield (
            f"Each brief comes up in {page.runs} rounds. Rounds on one brief are alike, so the "
            "answer is about these briefs more than about briefs in general."
        )
    yield (
        "The check for hard-to-read text cannot judge text on a picture or a gradient, so it "
        "leaves that out."
    )
