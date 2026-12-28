"""The parts of the results page that every kind of task shares."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import asdict
from html import escape
from typing import Any

from openskillsbench.model import Outcome
from openskillsbench.results import Comparison, Review, duration, money

OUTCOMES = {
    Outcome.FINISHED: "Finished",
    Outcome.TIME_LIMIT: "Stopped at the time limit",
    Outcome.SPENDING_LIMIT: "Stopped at the spending limit",
    Outcome.LENGTH_LIMIT: "Stopped because its answers were too long",
    Outcome.ERROR: "Failed",
}


def text(value: object) -> str:
    return escape(str(value))


def raw(value: object) -> str:
    return f"<bdi>{text(value)}</bdi>"


def count(number: int, thing: str, things: str = "") -> str:
    return f"{number:,} {thing if number == 1 else things or f'{thing}s'}"


def document(page: Comparison[Any, Any], intro: str, parts: Iterable[str]) -> str:
    a, b = (result.setup.label for result in page.results[1:])
    title = f"{text(a)} or {text(b)}?"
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
<h1>{title}</h1><p>{intro}</p></div></header>
<main class="in">{"".join(parts)}</main>
</body>
</html>
"""


def spent(page: Comparison[Any, Any]) -> str:
    word = "of made-up cost" if page.run.stand_in else "spent"
    return f"{money(page.spent_usd)} {word} in total"


def _stand_in(page: Comparison[Any, Any]) -> str:
    if not page.run.stand_in:
        return ""
    return """<aside class="alert top"><div class="in"><strong>These numbers are made up.</strong>
No real model was used and nothing was spent. This page only shows that the comparison works.
</div></aside>"""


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


def answer(sentences: Sequence[str], notes: Iterable[str], rows: str, measured: str) -> str:
    alerts = "".join(f'<p class="alert">{text(note)}</p>' for note in notes)
    return f"""<section class="panel first" aria-labelledby="answer">
<h2 id="answer">The answer</h2>
<p class="lead">{text(" ".join(sentences))}</p>{alerts}</section>
<ul class="rows" aria-label="{measured}, setup against setup">{rows}</ul>"""


def notice(heading: str, body: str) -> str:
    return f"""<section class="panel first" aria-labelledby="answer">
<h2 id="answer">{heading}</h2>
<p class="alert">{body}</p></section>"""


def figures(review: Review[Any], *results: str) -> str:
    has_skill = review.planned.setup != "none"
    shown = (
        OUTCOMES[review.outcome],
        *results,
        count(review.tokens, "token"),
        money(review.cost_usd),
        duration(review.seconds),
        *(("Skill loaded" if review.loaded_skill else "Skill did not load",) if has_skill else ()),
    )
    return "".join(f"<span>{figure}</span>" for figure in shown)


def how_to_read(page: Comparison[Any, Any], rules: Iterable[str]) -> str:
    items = "".join(f"<li>{item}</li>" for item in (*rules, *_facts(page)))
    return f"""<section aria-labelledby="how"><h2 id="how">How to read this</h2>
<ul class="panel facts">{items}</ul></section>"""


def _facts(page: Comparison[Any, Any]) -> Iterator[str]:
    run, model = page.run, page.run.settings.model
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
    for prices in run.prices_used:
        each = ", ".join(f"{k.replace('_', ' ')} {v:g}" for k, v in asdict(prices).items())
        yield f"Prices in US dollars per million tokens: {each}."
    if len(run.prices_used) > 1:
        yield "The prices changed during this run. Each call is counted at the price set then."
    yield "Average costs leave out tries that failed. The total at the top includes them."
    prints = (f"{text(s.label)} {s.skill.fingerprint[:12]}" for s in run.setups if s.skill)
    yield (
        f"Claude Code {text(run.claude_code)}. Fingerprints: {', '.join(prints)}, "
        f"task {run.task_fingerprint[:12]}. "
        f"Sandbox image {text(', '.join(run.image_ids))}. Run {text(run.id)}."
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
.copy{margin-top:12px;padding:16px 22px;border:1px solid var(--line)}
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
