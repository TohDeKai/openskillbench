from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import asdict
from html import escape
from pathlib import Path
from typing import Any

from openskillsbench.model import Finding, Outcome, Task, Unmatched
from openskillsbench.runs import Run, SavedReview, read_calls, saved_reviews, spent, write_file
from openskillsbench.scoring import score_review
from openskillsbench.summary import (
    CLEAR_GAP,
    Comparison,
    Gap,
    Review,
    SetupResult,
    answer,
    by_setup,
    duration,
    gaps,
    money,
    skill_use,
    to_json,
    warnings,
)

OUTCOMES = {
    Outcome.FINISHED: "Finished",
    Outcome.TIME_LIMIT: "Stopped at the time limit",
    Outcome.SPENDING_LIMIT: "Stopped at the spending limit",
    Outcome.ERROR: "Failed",
}
CALLS = {
    "more": ("good", "More bugs"),
    "fewer": ("bad", "Fewer bugs"),
    "too close to call": ("open", "Too close to call"),
}


def write_results(run: Run, task: Task, key: str | None = None) -> Path:
    reviews = [_read_review(run, task, saved) for saved in saved_reviews(run)]
    page = Comparison(run, task, by_setup(run.setups, reviews), spent(run))
    data = json.dumps(to_json(page), indent=2) + "\n"
    write_file(run.folder / "results.json", data.encode(), key)
    target = run.folder / "results.html"
    write_file(target, _to_html(page).encode("utf-8", "replace"), key)
    return target


def _read_review(run: Run, task: Task, saved: SavedReview) -> Review:
    setup = next(setup for setup in run.setups if setup.id == saved.planned.setup)
    findings = saved.folder / "findings.txt"
    text = findings.read_text("utf-8") if findings.exists() else None
    with (saved.folder / "transcript.jsonl").open("rb") as transcript:
        use = skill_use(transcript, setup.skill)
    calls = read_calls(saved.folder)
    score = score_review(text, task)
    return Review(saved.planned, saved.outcome, saved.seconds, calls, score, use)


def _t(value: object) -> str:
    return escape(str(value))


def _raw(value: object) -> str:
    return f"<bdi>{_t(value)}</bdi>"


def _count(number: int, thing: str) -> str:
    return f"{number:,} {thing}{'' if number == 1 else 's'}"


def _place(finding: Finding) -> str:
    return f"<code>{_raw(finding.file)}<wbr>:{finding.line}</code>"


def _to_html(page: Comparison) -> str:
    a, b = (result.setup.label for result in page.results[1:])
    title = f"{_t(a)} or {_t(b)}?"
    parts = (_answer, _numbers, _bugs, _by_hand, _reviews, _how_to_read)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} openskillsbench</title>
<style>{CSS}</style>
</head>
<body>
{_stand_in(page)}
<header><div class="in"><p class="brand">openskillsbench</p>
<h1>{title}</h1><p>{_intro(page)}</p></div></header>
<main class="in">{"".join(part(page) for part in parts)}</main>
</body>
</html>
"""


def _stand_in(page: Comparison) -> str:
    if not page.run.stand_in:
        return ""
    return """<aside class="alert top"><div class="in"><strong>These numbers are made up.</strong>
No real model was used and nothing was spent. This page only shows that the comparison works.
</div></aside>"""


def _intro(page: Comparison) -> str:
    word = "of made-up cost" if page.run.stand_in else "spent"
    return (
        f"Code review task: {_t(page.task.title)}. Model: {_t(page.run.settings.model.name)}. "
        f"{len(page.reviews)} of {len(page.run.plan)} reviews done on this run, "
        f"started {_t(page.run.created[:10])}. "
        f"{money(page.spent_usd)} {word} in total, including reviews that did not finish."
    )


def _answer(page: Comparison) -> str:
    sentences = answer(page.results, page.runs)
    notes = list(warnings(page.results) if sentences else ())
    if page.run.task_fingerprint != page.task.fingerprint:
        notes.append("The task has changed since these reviews ran, so the scores may be wrong.")
    alerts = "".join(f'<p class="alert">{_t(note)}</p>' for note in notes)
    if not sentences:
        return f"""<section class="panel first" aria-labelledby="answer">
<h2 id="answer">Not finished yet</h2>
<p class="alert">{len(page.reviews)} of {len(page.run.plan)} reviews are done, so there is no
conclusion yet. Run the same command again to do the rest.</p>{alerts}</section>"""
    rows = "".join(_call(gap) for gap in gaps(page.results, page.runs))
    return f"""<section class="panel first" aria-labelledby="answer">
<h2 id="answer">The answer</h2>
<p class="lead">{_t(" ".join(sentences))}</p>{alerts}</section>
<ul class="rows" aria-label="Bugs found, setup against setup">{rows}</ul>"""


def _call(gap: Gap) -> str:
    colour, words = CALLS[gap.verdict]
    mine, theirs = gap.first.bugs_per_review or 0, gap.second.bugs_per_review or 0
    return f"""<li class="row"><p><strong>{_t(gap.first.setup.label)}</strong>
against {_t(gap.second.name)}</p>
<p class="muted">{mine:.1f} bugs against {theirs:.1f}</p>
<p class="big">{gap.difference:+.1f}</p>
<p class="call {colour}"><strong>{words}</strong></p></li>"""


def _table(caption: str, head: Sequence[str], rows: Iterable[Sequence[str]], kind: str) -> str:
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


def _numbers(page: Comparison) -> str:
    most = len(page.task.bugs)
    spread = "".join(_spread(result, most) for result in page.results)
    head = ("Average of the runs", *(_t(result.setup.label) for result in page.results))
    rows = [
        (label, *(show(result) if result.reviews else "–" for result in page.results))
        for label, show in _figures(most)
    ]
    return f"""<section aria-labelledby="numbers"><h2 id="numbers">The numbers</h2>
<p class="say">Each block is one review, placed by how many of the {most} bugs it found.
The figure beside them is the average.</p>
<div class="rows">{spread}</div>
<div class="panel">{_table("Effectiveness and cost for each setup", head, rows, "three")}</div>
</section>"""


def _figures(most: int) -> tuple[tuple[str, Any], ...]:
    def per_bug(result: SetupResult) -> str:
        return "no bug found" if result.cost_per_bug is None else money(result.cost_per_bug)

    def loaded(result: SetupResult) -> str:
        return f"{result.loaded} of {len(result.reviews)}" if result.setup.skill else "–"

    return (
        (
            f"<b>Effectiveness:</b> bugs found, out of {most}",
            lambda r: f'<span class="big">{r.bugs_per_review:.1f}</span>',
        ),
        ("Lowest and highest run", lambda r: f"{min(r.bugs)} to {max(r.bugs)}"),
        ("False alarms per review", lambda r: f"{r.false_alarms:.1f}"),
        ("Runs where the skill loaded", loaded),
        ("<b>Cost</b> per review", lambda r: f'<span class="big">{money(r.cost_usd)}</span>'),
        ("Cost per bug found", per_bug),
        ("Time per review", lambda r: duration(r.seconds)),
        ("Tokens per review", lambda r: f"{r.tokens:,.0f}"),
    )


def _spread(result: SetupResult, most: int) -> str:
    counts = Counter(result.bugs)
    columns = "".join(
        f"<span>{'<i></i>' * counts[number]}<b>{number}</b></span>" for number in range(most + 1)
    )
    runs = ", ".join(str(number) for number in result.bugs) or "no reviews yet"
    average = "–" if result.bugs_per_review is None else f"{result.bugs_per_review:.1f}"
    return f"""<div class="row spread"><p><strong>{_t(result.setup.label)}</strong></p>
<div class="scale" role="img" aria-label="Bugs found in each run: {runs}">{columns}</div>
<p class="big">{average}</p></div>"""


def _bugs(page: Comparison) -> str:
    head = ("Planted bug", *(_t(result.setup.label) for result in page.results))
    rows = [
        (
            f"{_t(bug.title)}<br><code>{_t(bug.places[0].file)}:{bug.places[0].first}</code>",
            *(f"{result.found(bug.id)} of {len(result.reviews)}" for result in page.results),
        )
        for bug in page.task.bugs
    ]
    return f"""<section aria-labelledby="bugs"><h2 id="bugs">Which bugs each setup found</h2>
<div class="panel">{_table("Runs that found each planted bug", head, rows, "three")}</div>
</section>"""


def _by_hand(page: Comparison) -> str:
    rows = [
        (
            f"{_t(result.setup.label)}, run {review.planned.run}",
            _place(miss.finding),
            _raw(miss.finding.problem),
            _miss_note(page.task, miss),
        )
        for result in page.results
        for review in result.reviews
        for miss in review.score.unmatched
    ]
    head = ("Review", "Place", "What the review said", "Note")
    table = _table("Findings that match no planted bug", head, rows, "list")
    return f"""<section aria-labelledby="hand"><h2 id="hand">Findings to check by hand</h2>
<p class="say">These are on no planted bug. They count as false alarms unless a person reads
them and decides otherwise.</p>
<div class="panel">{table if rows else "<p>There are none.</p>"}</div></section>"""


def _miss_note(task: Task, miss: Unmatched) -> str:
    title = next((item.title for item in task.look_alikes if item.id == miss.look_alike), None)
    return f"False alarm on a look-alike: {_t(title)}" if title else "False alarm"


def _reviews(page: Comparison) -> str:
    items = "".join(_review(page, review) for review in page.reviews)
    return f"""<section aria-labelledby="every"><h2 id="every">Every review</h2>
<p class="say">In the order they ran. Open one to see its findings.</p>
<div class="rows">{items or '<p class="panel">No review is finished yet.</p>'}</div></section>"""


def _review(page: Comparison, review: Review) -> str:
    titles = {bug.id: bug.title for bug in page.task.bugs}
    results = [
        *((hit.finding, f"Found: {_t(titles[hit.bug])}") for hit in review.score.matches),
        *((miss.finding, _miss_note(page.task, miss)) for miss in review.score.unmatched),
    ]
    rows = [(_place(finding), _raw(finding.problem), result) for finding, result in results]
    body = "<p>It reported no findings.</p>"
    if not review.score.readable:
        body = "<p>Its findings file could not be read, so it counts as no findings.</p>"
    elif rows:
        body = _table("Its findings", ("Place", "What the review said", "Result"), rows, "list")
    has_skill = review.planned.setup != "none"
    figures = (
        OUTCOMES[review.outcome],
        f"{_count(len(review.score.bugs_found), 'bug')} found",
        _count(len(review.score.unmatched), "false alarm"),
        _count(review.tokens, "token"),
        money(review.cost_usd),
        duration(review.seconds),
        *(("Skill loaded" if review.use.loaded else "Skill did not load",) if has_skill else ()),
    )
    shown = "".join(f"<span>{figure}</span>" for figure in figures)
    return f"""<details><summary><strong>{review.planned.number}.
{_t(page.label(review))}, run {review.planned.run}</strong>{shown}</summary>
<div class="panel">{body}</div></details>"""


def _how_to_read(page: Comparison) -> str:
    items = "".join(f"<li>{item}</li>" for item in _facts(page))
    return f"""<section aria-labelledby="how"><h2 id="how">How to read this</h2>
<ul class="panel facts">{items}</ul></section>"""


def _facts(page: Comparison) -> Iterator[str]:
    run, model = page.run, page.run.settings.model
    yield "This is one task and one model. It does not show which skill is better in general."
    rule = f"A gap counts only from {CLEAR_GAP} bugs per review. Smaller gaps are often luck."
    if page.runs == 5:
        rule += " In a simulation two equal skills were wrongly called different "
        rule += "about 3% of the time."
    yield rule
    used = ", ".join(
        f"{_t(result.setup.label)}: {result.used_built_in} of {len(result.reviews)} runs"
        for result in page.results
    )
    yield f"Claude Code’s own built-in skills stay on in every setup. Runs that used one: {used}."
    asked = Counter(call.asked_for for review in page.reviews for call in review.calls)
    asked.pop(model.name, None)
    others = ", ".join(f"{_raw(name)} ({_count(n, 'call')})" for name, n in asked.items())
    yield f"Calls that asked for another model than {_t(model.name)}: {others or 'none'}."
    yield f"The model’s address is {_t(model.address)}."
    for prices in run.prices_used:
        each = ", ".join(f"{k.replace('_', ' ')} {v:g}" for k, v in asdict(prices).items())
        yield f"Prices in US dollars per million tokens: {each}."
    if len(run.prices_used) > 1:
        yield "The prices changed during this run. Each call is counted at the price set then."
    yield "Cost per review leaves out attempts that failed. The total at the top includes them."
    prints = (f"{_t(s.label)} {s.skill.fingerprint[:12]}" for s in run.setups if s.skill)
    yield (
        f"Claude Code {_t(run.claude_code)}. Fingerprints: {', '.join(prints)}, "
        f"task {run.task_fingerprint[:12]}. "
        f"Sandbox image {_t(', '.join(run.image_ids))}. Run {_t(run.id)}."
    )


CSS = """
:root{--ground:#E6EFE8;--band:#0B4A3B;--ink:#0C2B22;--muted:#3F5A50;--line:#C6D6CB;--panel:#FFF;
--tint:#D3EBDD;--on-band:#D5EBDD;--good:#35B87F;--open:#FFD23F;--bad:#F4704F}
*{box-sizing:border-box}
body{margin:0;background:var(--ground);color:var(--ink);color-scheme:light;overflow-wrap:anywhere;
font:16px/1.5 Archivo,Arial,sans-serif}
h1,h2,p,ul{margin:0;padding:0}
.in{max-width:1408px;margin:0 auto;padding-inline:64px}
header{background:var(--band);color:var(--on-band)}
header .in{padding-block:24px 64px}
header p{max-width:74ch;font-size:18px}
.brand{font-stretch:115%;font-weight:700;color:#fff}
h1,.big{font-stretch:72%;font-weight:800;letter-spacing:-.01em;line-height:1}
h1{margin:20px 0 14px;font-size:clamp(36px,6vw,72px);color:#fff;text-wrap:balance}
h2{margin-bottom:12px;font-size:28px;line-height:1.15;font-stretch:85%;font-weight:750}
section{margin-top:44px}main{padding-bottom:64px}.panel{background:var(--panel);padding:22px 28px}
.first{margin-top:-28px;position:relative}
.lead{max-width:66ch;font-size:21px}.say{max-width:66ch;margin-bottom:12px}.muted{color:var(--muted)}
.alert{margin-top:16px;padding:16px 22px;background:var(--open);font-weight:600}
.top{margin:0;padding-inline:0;font-weight:400}.top strong{font-size:20px}
.rows{display:grid;gap:6px;list-style:none}
.first+.rows,.rows+.panel{margin-top:6px}
.row{display:grid;grid-template-columns:minmax(0,5fr) minmax(0,4fr) 128px 248px;align-items:center;
min-height:88px;padding-left:28px;background:var(--panel)}
.row strong{font-size:20px}
.row .big{padding-right:22px;font-size:48px;text-align:right}
.call{display:flex;align-items:center;align-self:stretch;padding:8px 22px;color:#05231A}
.call strong{font-size:24px;font-stretch:85%;line-height:1.15}
.good{background:var(--good)}.open{background:var(--open)}.bad{background:var(--bad)}
.spread{grid-template-columns:minmax(0,3fr) minmax(0,7fr) 128px}
.scale{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr);align-self:end}
.scale span{display:flex;flex-direction:column;justify-content:end;align-items:center;gap:3px;
padding-top:12px}
.scale i{width:70%;max-width:56px;height:12px;background:var(--ink)}
.scale b{align-self:stretch;border-top:2px solid var(--ink);text-align:center;font-weight:600}
table{width:100%;border-collapse:collapse;text-align:left}
caption{padding-bottom:12px;text-align:left;font-size:18px;font-weight:700}
th,td{padding:10px 20px 10px 0;border-top:1px solid var(--line);vertical-align:top}
thead th{border-top:0;border-bottom:3px solid var(--ink)}
tbody th{font-weight:500}
.list{table-layout:fixed}.list thead th:is(:first-child,:last-child,:nth-last-child(3)){width:22%}
.three :is(th,td){width:22%}.three :is(th,td):first-child{width:34%}
td .big{font-size:32px}code{font:14px/1.5 ui-monospace,Menlo,Consolas,monospace}
summary{display:flex;flex-wrap:wrap;gap:4px 22px;padding:16px 28px;background:var(--panel);
cursor:pointer}summary::before{content:"+";width:1ch;font-weight:800}
[open]>summary::before{content:"–"}summary strong{flex:1 1 240px}
summary:hover,[open]>summary{background:var(--tint)}
summary:focus-visible{outline:3px solid var(--ink);outline-offset:2px}
.facts{padding-left:48px}.facts li{max-width:74ch;margin-block:8px}
@media (prefers-reduced-motion:no-preference){.call{animation:call 620ms cubic-bezier(.16,1,.3,1)}
@keyframes call{from{clip-path:inset(0 100% 0 0)}to{clip-path:inset(0)}}}
@media (max-width:820px){
.in{padding-inline:20px}.panel{padding:18px 20px}
.row{grid-template-columns:minmax(0,1fr) auto;padding:14px 0 0 20px;gap:4px 12px}
.row .big{grid-column:2;grid-row:1;font-size:40px;padding-right:20px}
.row .muted,.scale{grid-column:1/-1}.scale{margin:0 20px 14px 0}
.call{grid-column:1/-1;margin:8px 0 0 -20px;padding:12px 20px}
summary{padding:14px 20px}summary strong{flex-basis:70%}
table,thead,tbody,caption{display:block}
.three tr{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:4px 10px;padding:10px 0;
border-top:1px solid var(--line)}
.three :is(th,td),.three :is(th,td):first-child{width:auto;padding:0;border:0}
.three tbody th{grid-column:1/-1}.three thead th:first-child{grid-column:1/-1}
td .big{font-size:clamp(16px,5vw,26px)}
.list thead{position:absolute;clip-path:inset(50%);width:1px;height:1px;overflow:hidden}
.list tr{display:block;padding:12px 0;border-top:1px solid var(--line)}
.list :is(th,td){display:block;padding:2px 0;border:0}
.list td::before{content:attr(data-label) ": ";font-weight:600}
}
"""
