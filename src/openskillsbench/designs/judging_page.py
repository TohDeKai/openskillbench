"""The pages of the blind choices. Nothing on them says which setup made a design."""

from __future__ import annotations

import re
from html import escape
from typing import TYPE_CHECKING

from openskillsbench.designs import live
from openskillsbench.designs.choices import Entry, Round
from openskillsbench.look import LOOK, TAB_ICON

if TYPE_CHECKING:
    from openskillsbench.designs.judging import Judging

SIDES = ("Left", "Middle", "Right")
ORDINALS = ("1st", "2nd", "3rd")


def round_page(judging: Judging, number: int, host: str, *, nonce: str, look: str = "") -> str:
    one, size = judging.asked[number], len(judging.asked)
    chosen = judging.choices.rounds.get(one.id, {})
    columns = "".join(
        _column(judging, number, position, host, chosen.get(entry.setup))
        for position, entry in enumerate(one.entries)
    )
    back = f'<a class="button" href="{number}">Back</a>' if number else ""
    head = f"""<header class="task"><div class="row"><h1>Which would you put online?</h1>
<fieldset class="size"><legend>Show them on a</legend>
<label><input type="radio" name="size" value="laptop" checked><span>Laptop</span></label>
<label><input type="radio" name="size" value="phone" id="phone"><span>Phone</span></label>
</fieldset>{_leave(judging)}</div>
<div class="about"><p><strong>Round {number + 1} of {size}.</strong>
{_article(one.brief.kind)} {escape(one.brief.kind)}: {escape(one.brief.title)}.</p>
<details><summary>Read the brief</summary><div class="brief">{_brief(one)}</div></details></div>
</header>"""
    body = f"""<main><form method="post"><div class="three">{columns}</div>
<div class="dock bar"><p>Too close to choose? Give both the same place.</p>{back}
<button class="go">Save and go on</button></div></form>
<dialog aria-labelledby="live"><div class="top"><h2 id="live"></h2>
<fieldset class="size"><legend>Width</legend>
<label><input type="radio" name="width" checked><span>Full</span></label>
<label><input type="radio" name="width" id="narrow"><span>Phone</span></label></fieldset>
<button type="button" id="close">Back to all three</button></div>
<iframe title="The page, live" sandbox="{live.SANDBOX}"></iframe>
</dialog><script nonce="{nonce}">{SCRIPT}</script></main>"""
    return _document(judging, f"Round {number + 1} of {size}", head + body, nonce, look)


def end_page(judging: Judging, *, nonce: str, look: str = "") -> str:
    size = len(judging.asked)
    head = f"""<h1>Ready to see who made what?</h1>
<p class="lead">You have ranked all {size} rounds. You can still go back and change a choice. After
the next step you cannot, because you will know the makers.</p>
<form method="post" class="ask"><button class="go">Show who made what</button>
<a class="button" href="{size}">Back</a></form>"""
    return _document(judging, "All rounds done", _alone(head), nonce, look)


def goodbye_page(judging: Judging, *, nonce: str, look: str = "") -> str:
    where = "They open in another tab. You can close this one."
    if judging.back:
        where = f'You find them in <a href="{escape(judging.back)}">My runs</a>.'
    head = f"""<h1>Your results are on their way</h1><p class="lead">Your choices are saved.
{where}</p>"""
    return _document(judging, "Saved", _alone(head), nonce, look)


def _alone(head: str) -> str:
    """A page with one thing to say and no pictures."""
    return f'<main><div class="band"><div class="in">{head}</div></div></main>'


def _column(judging: Judging, number: int, position: int, host: str, place: int | None) -> str:
    one, side = judging.asked[number], SIDES[position]
    entry = one.entries[position]
    if not entry.look.shown:
        return f"""<section class="page"><div class="top"><h2>{side}</h2></div>
<p class="none">No page that can be shown was made here. It comes last by itself.</p></section>"""
    pictures = "".join(
        f'<img class="{size}" src="{number + 1}/{position}/{size}" alt="">'
        for size in ("laptop", "phone")
    )
    url = f"{host}/live/{judging.live_ids[entry.folder]}/"
    return f"""<section class="page" aria-labelledby="side-{position}">
<div class="top"><h2 id="side-{position}">{side}</h2>
<button type="button" class="open" data-url="{url}" data-side="{side}">Try it live</button></div>
<div class="window" tabindex="0" role="group" aria-label="Picture of the {side.lower()} page">
{pictures}</div>{_places(one, entry, position, side, place)}</section>"""


def _places(one: Round, entry: Entry, position: int, side: str, chosen: int | None) -> str:
    choices = "".join(
        f'<label><input type="radio" name="place-{position}" value="{place}" required'
        f"{' checked' if place == chosen else ''}><span>{ORDINALS[place - 1]}</span></label>"
        for place in range(1, len(one.shown) + 1)
    )
    return f"""<fieldset class="places"><legend>Place for the {side.lower()} page</legend>
{choices}</fieldset>"""


def _leave(judging: Judging) -> str:
    if not judging.back:
        return ""
    return f'<a class="leave" href="{escape(judging.back)}">Go on later</a>'


def _article(kind: str) -> str:
    return "An" if kind[:1] in "aeiou" else "A"


def _brief(one: Round) -> str:
    """The briefs use only paragraphs, lists and bold words."""
    parts = []
    for block in one.brief.text.strip().split("\n\n"):
        words = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escape(block))
        if words.startswith("- "):
            items = "".join(f"<li>{item}</li>" for item in words[2:].split("\n- "))
            parts.append(f"<ul>{items}</ul>")
        else:
            parts.append(f"<p>{words}</p>")
    return "".join(parts)


def _document(judging: Judging, title: str, body: str, nonce: str, look: str) -> str:
    made_up = (
        '<aside class="made-up"><b>These pages are made up.</b> They come from the free '
        "stand-in, to show how choosing works.</aside>"
        if judging.run.stand_in
        else ""
    )
    chosen = f' data-look="{look}"' if look else ""
    return f"""<!doctype html>
<html lang="en"{chosen}>
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}, openskillsbench</title>{TAB_ICON}
<style nonce="{nonce}">{LOOK}{CSS}</style></head>
<body>{made_up}{body}</body>
</html>
"""


CSS = """
body{--around:324px;display:flex;flex-direction:column}
body:has(.made-up){--around:366px}
body:has(.three)::before{display:none}
.made-up{padding:8px 24px;border-bottom:1px solid var(--line);background:var(--open-wash);
text-align:center}
.made-up b{color:var(--open)}
.task{padding:14px 24px 0}
.row{display:flex;flex-wrap:wrap;align-items:center;gap:8px 20px}
.row h1{margin-right:auto;font-size:28px;letter-spacing:-.015em}
.about{display:flex;flex-wrap:wrap;align-items:baseline;gap:0 16px;margin-top:2px;
color:var(--muted)}
.about strong{color:var(--ink)}
.about summary{width:fit-content;list-style:none;border-radius:4px;color:var(--ink);
font-weight:500;cursor:pointer;text-decoration:underline;text-decoration-color:var(--edge);text-underline-offset:4px}
.about summary::-webkit-details-marker{display:none}
.about summary:hover{text-decoration-color:currentColor}
.about [open]{flex-basis:100%}
.brief{max-width:80ch;margin:12px 0 8px;padding:20px 24px;border:1px solid var(--line);
border-radius:12px;background:var(--panel);color:var(--ink)}
.brief>*+*{margin-top:10px}.brief ul{padding-left:20px}
.ask{display:flex;flex-wrap:wrap;justify-content:center;gap:12px;margin-top:32px}
main,main>form{flex:1;display:flex;flex-direction:column}
.three{flex:1;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));align-content:center;
gap:16px;padding:14px 24px}
.page{display:flex;flex-direction:column;border:1px solid var(--line);border-radius:12px;
background:var(--panel)}
.top{display:flex;align-items:center;justify-content:space-between;gap:12px;min-height:48px;
padding-inline:16px}
.top h2{font-size:18px}
.page .open{min-height:36px;padding:0;border:0;border-radius:4px;background:none;
text-decoration:underline;text-decoration-color:var(--edge);text-underline-offset:4px}
.page .open:hover{text-decoration-color:currentColor}
.window{max-height:max(260px,calc(100vh - var(--around)));overflow-y:auto;border:solid var(--line);
border-width:1px 0;background:#fff;scrollbar-color:#8A8478 transparent}
.window:focus-visible{outline:2px solid var(--ink);outline-offset:2px}
.window img{display:block;width:100%;height:auto}
.window .phone{display:none;width:min(375px,100%);margin:0 auto}
body:has(#phone:checked) .laptop{display:none}
body:has(#phone:checked) .phone{display:block}
.none{flex:1;display:grid;place-content:center;min-height:200px;padding:40px;
border-top:1px solid var(--line);color:var(--muted);text-align:center}
.places{display:grid;grid-auto-flow:column;grid-auto-columns:1fr;gap:6px;margin-top:auto;padding:8px}
.places legend{position:absolute;clip-path:inset(50%);width:1px;height:1px;overflow:hidden}
.places label{position:relative}
.places input{position:absolute;inset:0;width:100%;height:100%;margin:0;opacity:0;cursor:pointer}
.places span{display:grid;place-items:center;height:48px;border:1px solid var(--line);
border-radius:8px;background:var(--well);font:600 19px/1 var(--head);
transition:background-color 150ms,border-color 150ms,color 150ms}
.places label:hover span{border-color:var(--edge);background:var(--raise)}
.places input:checked+span{border-color:var(--ink);background:var(--ink);color:var(--on-ink)}
.places input:focus-visible+span{outline:2px solid var(--ink);outline-offset:2px}
html{scroll-padding:16px 0 110px}
.bar p{margin-right:auto;color:var(--muted)}
dialog{width:100vw;height:100vh;max-width:none;max-height:none;padding:0;border:0;
background:var(--well);color:var(--ink)}
dialog[open]{display:flex;flex-direction:column}
dialog .top{padding:8px 24px;border-bottom:1px solid var(--line);background:var(--panel)}
dialog .top h2{margin-right:auto}
iframe{flex:1;width:100%;margin:0 auto;border:0;background:#fff}
dialog:has(#narrow:checked) iframe{width:375px}
@media (max-width:860px){.task{padding:14px 16px 0}
.three{grid-template-columns:minmax(0,1fr);gap:20px;padding:14px 16px}
.row h1{flex-basis:100%}.row .size{margin-right:auto}
.row legend{position:absolute;clip-path:inset(50%);width:1px;height:1px;overflow:hidden}
.window{max-height:60vh}.bar{padding-left:7px}.bar p{display:none}.bar .go{flex:1}
dialog .top{flex-wrap:wrap;padding:8px 16px}}
@media (max-width:480px){dialog .size{display:none}}
"""

SCRIPT = """
const all = (what, from = document) => [...from.querySelectorAll(what)];
const windows = all(".window");
let leader = null, release;
for (const one of windows) {
  one.addEventListener("scroll", () => {
    if (leader && leader !== one) return;
    leader = one;
    for (const other of windows) if (other !== one) other.scrollTop = one.scrollTop;
    clearTimeout(release);
    release = setTimeout(() => { leader = null; }, 150);
  }, { passive: true });
}
const groups = all(".places");
for (const group of groups) {
  group.addEventListener("change", () => {
    const taken = groups.map((it) => it.querySelector(":checked")?.value);
    const open = groups.filter((_, at) => !taken[at]);
    const given = taken.filter(Boolean);
    if (open.length !== 1 || new Set(given).size !== given.length) return;
    all("input", open[0]).find((it) => !given.includes(it.value)).checked = true;
  });
}
const dialog = document.querySelector("dialog"), frame = dialog.querySelector("iframe");
for (const button of all(".open")) {
  button.addEventListener("click", () => {
    dialog.querySelector("h2").textContent = button.dataset.side;
    frame.src = button.dataset.url;
    dialog.showModal();
  });
}
document.getElementById("close").addEventListener("click", () => dialog.close());
dialog.addEventListener("close", () => { frame.src = "about:blank"; });
"""
