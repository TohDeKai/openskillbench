"""Pages for the stand-in model to write, so that a trial run has something to choose between."""

from __future__ import annotations

import random
from html import escape

from openskillsbench.model import Brief

LOOKS = (
    ("#1b2a41", "#f4f1de", "#e07a5f", '"League Spartan"', "center"),
    ("#fdf6ec", "#2f2a26", "#a4452c", '"EB Garamond"', "left"),
    ("#ffffff", "#14213d", "#0b7a75", "Inter", "left"),
    ("#10231c", "#e8f5ee", "#f2c14e", '"Bebas Neue"', "left"),
    ("#ece4f7", "#2b193d", "#6a3fb5", "Manrope", "center"),
)
FAULTS = (
    '<p style="width:900px">This line is too wide for a phone.</p>',
    '<p style="color:#999;background:#aaa">This line is hard to read.</p>',
    "<script>throw new Error('made up')</script>",
)
FAULT_RATE = 0.25
PAGE = """\
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
body{{margin:0;background:{ground};color:{ink};font:18px/1.6 Karla,sans-serif;text-align:{side}}}
main{{max-width:900px;margin:auto;padding:12vh 24px;overflow-wrap:anywhere}}
h1{{font:700 clamp(40px,8vw,84px)/1.05 {font},serif;margin:0 0 24px}}
ul{{list-style:none;padding:0;display:grid;gap:12px;
grid-template-columns:repeat(auto-fit,minmax(220px,1fr))}}
li{{padding:20px;border:2px solid {accent}}}
button{{padding:14px 28px;border:0;background:{accent};color:{ground};font:700 18px Karla}}
</style>
</head>
<body>
<main>
<p>A made-up page from the stand-in</p>
<h1>{title}</h1>
<ul>{items}</ul>
<button onclick="this.textContent = 'It works'">Try me</button>
{faults}
</main>
</body>
</html>
"""


def made_up_page(brief: Brief, chance: random.Random) -> str:
    ground, ink, accent, font, side = chance.choice(LOOKS)
    items = [line[2:] for line in brief.text.splitlines() if line.startswith("- ")]
    return PAGE.format(
        title=escape(brief.title),
        items="".join(f"<li>{escape(item)}</li>" for item in items),
        faults="".join(fault for fault in FAULTS if chance.random() < FAULT_RATE),
        ground=ground,
        ink=ink,
        accent=accent,
        font=font,
        side=side,
    )
