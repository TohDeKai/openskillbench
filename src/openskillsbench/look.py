"""The look that every page shares: the colours, the typefaces, the logo and the parts that repeat.

The typefaces, the logo and the icon are inside each page, so that it looks the same on every
computer and a results page can be moved or sent as one file.
"""

from __future__ import annotations

from base64 import b64encode
from pathlib import Path

HERE = Path(__file__).parent
# Each file holds every weight from the first to the last.
FACES = (
    ("Gabarito", "400 900", "gabarito.woff2"),
    ("Figtree", "300 900", "figtree.woff2"),
)
# What the rules of a page have to allow for the typefaces.
FONT_RULE = "font-src data:"
# A cookie with this name holds the choice of light or dark. The computer decides without it.
LOOK_COOKIE = "openskillsbench-look"
LOOKS = {
    "light": (
        "Light",
        '<circle cx="12" cy="12" r="4"/><path d="M12 3v1.5M12 19.5V21M3 12h1.5M19.5 12H21'
        'M5.6 5.6l1.1 1.1M17.3 17.3l1.1 1.1M5.6 18.4l1.1-1.1M17.3 6.7l1.1-1.1"/>',
    ),
    "dark": ("Dark", '<path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5Z"/>'),
    "": (
        "Like this computer",
        '<rect x="3" y="4.5" width="18" height="12" rx="2"/><path d="M8.5 20h7M12 16.5V20"/>',
    ),
}
WARNING = '<path d="M12 4 2.8 19.5h18.4L12 4ZM12 10v4.5M12 17v.1"/>'


def _data(file: str) -> str:
    return b64encode((HERE / file).read_bytes()).decode()


def _face(family: str, weights: str, file: str) -> str:
    return (
        f'@font-face{{font-family:"{family}";font-weight:{weights};font-display:block;'
        f'src:url(data:font/woff2;base64,{_data(f"fonts/{file}")}) format("woff2")}}'
    )


def icon(drawing: str) -> str:
    return f'<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">{drawing}</svg>'


def look_switch(chosen: str = "") -> str:
    """Light, dark or like the computer. It needs no script, so it also works in a saved page."""
    choices = "".join(
        f'<label title="{name}"><input type="radio" name="look" id="look-{value or "auto"}" '
        f'value="{value}" aria-label="{name}" autocomplete="off"'
        f"{' checked' if value == chosen else ''}>{icon(drawing)}</label>"
        for value, (name, drawing) in LOOKS.items()
    )
    return f'<div class="looks" role="radiogroup" aria-label="Colours">{choices}</div>'


def alert_box(heading: str, body: str) -> str:
    """Something that needs a person. Both texts are HTML."""
    return f"<div>{icon(WARNING)}<strong>{heading}</strong><p>{body}</p></div>"


LOGO = (HERE / "logo.svg").read_text().strip()
TAB_ICON = f'<link rel="icon" href="data:image/svg+xml;base64,{_data("icon.svg")}">'
LOOK = "".join(_face(*face) for face in FACES) + (HERE / "look.css").read_text()
