"""Reads the briefs for pages to design, and says what the agent gets for each one."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Collection
from pathlib import Path

from openskillsbench import repository
from openskillsbench.model import Assignment, Brief, BriefSet, PlannedReview, UserError

ANSWER_FILE = "index.html"
FONTS_LIST = Path(__file__).parent / "browser" / "fonts.css"
PAGE = "Design and build a page: {title}. The brief is in brief.md.\n\n"
HERO = """\
Design and build the hero of a web page: {title}. The brief is in brief.md.

The hero is the first screen, which a visitor sees before scrolling. Build only the hero, and \
nothing that comes below it. On a laptop, 1280 by 800, all of it shows without scrolling.

"""
RULES = """\
Write it as one file, index.html, in this folder, with its CSS and JavaScript inside it. Keep it \
under 1 MB. How it looks is up to you. It has to work on a laptop and on a phone.

There is no internet here, so web fonts, libraries, photos and other outside files do not load. \
Draw any pictures yourself, with CSS or SVG. These fonts are installed, and visitors will have \
them too: Inter, Inter Display, Manrope, Karla, League Spartan, Bebas Neue, EB Garamond, \
Vollkorn and JetBrains Mono.

You can look at your page. `screenshot index.html laptop.png` saves what a laptop shows first, \
and `screenshot index.html phone.png 375x812` what a phone shows first. Run `screenshot` by \
itself to see how to look further down. Then open the picture.

Use the facts in the brief as they are.
"""


def read_briefs(folder: Path, chosen: Collection[str] = ()) -> BriefSet:
    try:
        about = json.loads((folder / "task.json").read_text("utf-8"))
        known = [
            Brief(
                id=item["id"],
                kind=item["kind"],
                title=item["title"],
                text=(folder / "briefs" / f"{item['id']}.md").read_text("utf-8"),
            )
            for item in about["briefs"]
        ]
        title = str(about["title"])
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise UserError(f"The task in {folder} cannot be read: {error}.") from error
    if unknown := sorted(set(chosen) - {brief.id for brief in known}):
        raise UserError(f"The task {folder.name!r} has no brief called {', '.join(unknown)}.")
    briefs = tuple(brief for brief in known if not chosen or brief.id in chosen)
    return BriefSet(folder.name, title, briefs, _fingerprint(briefs))


def assignment(task: BriefSet, folder: Path, planned: PlannedReview) -> Assignment:
    """Set up a brief in its own folder inside this one, unless it is there already."""
    brief = next(brief for brief in task.briefs if brief.id == planned.problem)
    workspace = folder / brief.id
    if not workspace.exists():
        files = {"brief.md": f"# {brief.title}\n\n{brief.text}".encode()}
        repository.start(workspace, files, "Add the brief")
    return Assignment(prompt_for(brief), workspace, ANSWER_FILE, needs_browser=True)


def prompt_for(brief: Brief) -> str:
    return _template(brief).format(title=brief.title)


def is_hero(brief: Brief) -> bool:
    return brief.kind == "hero"


def _template(brief: Brief) -> str:
    return (HERO if is_hero(brief) else PAGE) + RULES


def _fingerprint(briefs: tuple[Brief, ...]) -> str:
    """Cover what the model gets to see."""
    templates = dict.fromkeys(_template(brief) for brief in briefs)
    texts = [[it.id, it.title, it.text] for it in briefs]
    facts = [*templates, FONTS_LIST.read_text("utf-8"), texts]
    return hashlib.sha256(json.dumps(facts).encode()).hexdigest()
