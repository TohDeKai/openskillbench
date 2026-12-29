"""The look that every page shares: the colours, the typefaces and the parts that repeat.

The typefaces are inside each page, so that it looks the same on every computer and a results page
can be moved or sent as one file.
"""

from __future__ import annotations

from base64 import b64encode
from pathlib import Path

HERE = Path(__file__).parent
FACES = (
    ("League Spartan", 700, "LeagueSpartan-Bold.otf"),
    ("Karla", 400, "Karla-Regular.otf"),
    ("Karla", 700, "Karla-Bold.otf"),
)
# What the rules of a page have to allow for the typefaces.
FONT_RULE = "font-src data:"


def _face(family: str, weight: int, file: str) -> str:
    data = b64encode((HERE / "fonts" / file).read_bytes()).decode()
    return (
        f'@font-face{{font-family:"{family}";font-weight:{weight};font-display:block;'
        f'src:url(data:font/otf;base64,{data}) format("opentype")}}'
    )


LOOK = "".join(_face(*face) for face in FACES) + (HERE / "look.css").read_text()
