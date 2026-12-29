"""Shows a finished page as it really is, and keeps it from sending anything anywhere.

The pages were made by a model that followed a stranger's skill, so they are not trusted. The same
rules hold while you choose, when a page comes from this computer's own small server, and later,
when it is opened from the results page as a file.
"""

from __future__ import annotations

import re
import shutil
import tarfile
from collections.abc import Iterable, Mapping
from html import escape
from pathlib import Path
from urllib.parse import quote

from openskillsbench.designs import FONTS_LIST
from openskillsbench.designs.choices import Entry, Round
from openskillsbench.docker import attach, pipe
from openskillsbench.look import FONT_RULE, LOOK
from openskillsbench.model import SetupId, UserError
from openskillsbench.runs import Run, write_file
from openskillsbench.sandbox import HARDENING, ensure_image

FOLDER = "live"
# Without the right to open windows or to replace the page around it.
SANDBOX = "allow-scripts allow-forms allow-same-origin"
DOCTYPE = re.compile(r"\s*(<!doctype[^>]*>)?", re.IGNORECASE)


def rules(fonts: str) -> str:
    """What a page may load: only what is inside it, and the fonts from this place."""
    return (
        f"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline' {fonts}; "
        f"font-src data: {fonts}; img-src data: blob:; media-src data: blob:; "
        "form-action 'none'; base-uri 'none'"
    )


def put_first(page: str, tags: str) -> str:
    """Add tags after the doctype. Before it, the page would be drawn by old rules."""
    start = DOCTYPE.match(page)
    at = start.end() if start else 0
    return f"{page[:at]}{tags}{page[at:]}"


def copy_fonts(target: Path) -> None:
    """Get the fonts of the sandbox, so that a live page looks the way its maker saw it."""
    command = ("tar", "-C", "/opt/pages/fonts", "-cf", "-", ".")
    options = ("run", "--rm", *HARDENING, "--network", "none")
    try:
        with attach(*options, ensure_image(browser=True), *command) as process:
            with tarfile.open(fileobj=pipe(process.stdout), mode="r|") as archive:
                archive.extractall(target, filter="data")
    except (OSError, tarfile.TarError) as error:
        raise UserError(f"Docker could not hand over the fonts: {error}") from error


def address(name: str) -> str:
    """Where the results page finds the live page of the design with this name."""
    return f"{FOLDER}/{quote(name)}.html"


def save(run: Run, rounds: Iterable[Round], labels: Mapping[SetupId, str], key: str | None) -> bool:
    """Save a live page for each design that can be shown, and say if their fonts are there too.

    Call it only after the reveal: the names of the files give the makers away.
    """
    shown = [(one, entry) for one in rounds for entry in one.shown]
    if not shown:
        return True
    folder = run.folder / FOLDER
    folder.mkdir(exist_ok=True)
    for one, entry in shown:
        _save_one(folder, one, entry, labels[entry.setup], key)
    return _has_fonts(folder)


def _has_fonts(folder: Path) -> bool:
    """Get the fonts once for a run. Without Docker the pages still open: they can come later."""
    fonts, partial = folder / "fonts", folder / ".fonts"
    if fonts.exists():
        return True
    shutil.rmtree(partial, ignore_errors=True)
    partial.mkdir()
    try:
        copy_fonts(partial)
    except UserError:
        shutil.rmtree(partial)
        return False
    partial.rename(fonts)
    return True


def _save_one(folder: Path, one: Round, entry: Entry, label: str, key: str | None) -> None:
    name = entry.name
    page = (entry.folder / "index.txt").read_text("utf-8", "replace")
    tags = (
        '<meta charset="utf-8">'
        f'<meta http-equiv="Content-Security-Policy" content="{rules("file:")}">'
        f'<link rel="stylesheet" href="fonts/{FONTS_LIST.name}">'
    )
    write_file(folder / f"{name}.page.html", put_first(page, tags).encode("utf-8", "replace"), key)
    write_file(folder / f"{name}.html", frame(name, one.brief.title, label).encode(), key)


def frame(name: str, title: str, label: str) -> str:
    """The page around a live page. It keeps the live page from leaving for another address."""
    title, label = escape(title), escape(label)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline';
{FONT_RULE}; frame-src file:">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}, made with {label}</title>
<style>{LOOK}{CSS}</style>
</head>
<body>
<header class="band"><h1>{label}</h1><p>{title}</p>
<fieldset><legend>Width</legend>
<label><input type="radio" name="width" checked><span>Full</span></label>
<label><input type="radio" name="width" id="narrow"><span>Phone</span></label></fieldset>
<a class="button" href="../results.html">Back to the results</a></header>
<iframe title="The page, live" sandbox="{SANDBOX}" src="{quote(name)}.page.html"></iframe>
</body>
</html>
"""


CSS = """
body{height:100vh;display:flex;flex-direction:column;background:var(--line)}
header{display:flex;flex-wrap:wrap;align-items:center;gap:8px 18px;padding:10px 24px}
h1{font-size:24px}
.button,span{min-height:40px;padding:0 14px;font:700 17px/1.2 var(--head)}
span{display:grid;place-items:center;border:2px solid #fff;color:#fff}
fieldset{display:flex;align-items:center;margin-left:auto}
legend{float:left;padding:0;margin-right:12px;font:17px/1.5 var(--text);letter-spacing:0}
label{position:relative}label+label span{border-left:0}
input{position:absolute;inset:0;width:100%;height:100%;margin:0;opacity:0;cursor:pointer}
input:checked+span{background:#fff;color:var(--ink)}
input:focus-visible+span{outline:3px solid var(--open);outline-offset:2px}
iframe{flex:1;width:100%;margin:0 auto;border:0;background:#fff}
body:has(#narrow:checked) iframe{width:375px;max-width:100%}
@media (max-width:860px){header{padding:10px 16px}fieldset{margin-left:0}}
@media (max-width:480px){fieldset{display:none}}
"""
