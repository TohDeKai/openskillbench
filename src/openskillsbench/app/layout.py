"""The frame around every page of the app, and the parts that several pages use."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from html import escape

from openskillsbench.app.style import CSS, SCRIPT
from openskillsbench.look import LOGO, LOOK, TAB_ICON, alert_box, look_switch
from openskillsbench.model import Model
from openskillsbench.runs import Run
from openskillsbench.tasks import known_tasks, title_of


@dataclass(frozen=True, slots=True)
class Frame:
    """What every page needs to know."""

    # The start of every address of the app, with its secret.
    home: str
    nonce: str
    is_running: bool = False
    # Light or dark, if that was chosen before.
    look: str = ""


def text(value: object) -> str:
    return escape(str(value))


def document(frame: Frame, title: str, body: str, *, here: str = "") -> str:
    """`here` is the page in the menu that is open."""
    links = [("", "Compare"), ("runs", "My runs")]
    if frame.is_running:
        links.append(("now", "Running now"))
    menu = "".join(
        f'<a href="{frame.home}{name}"{" aria-current=page" if name == here else ""}'
        f"{' class=live' if name == 'now' else ''}>{text(label)}</a>"
        for name, label in links
    )
    return f"""<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{text(title)}, openskillsbench</title>{TAB_ICON}
<style nonce="{frame.nonce}">{LOOK}{CSS}</style></head>
<body>
<header class="menu"><a class="logo" href="{frame.home}" aria-label="openskillsbench">{LOGO}</a>
<nav aria-label="Main">{menu}</nav>{look_switch(frame.look)}</header>
<main>{body}</main>
<script nonce="{frame.nonce}">{SCRIPT}</script>
</body>
</html>
"""


def band(body: str) -> str:
    """The top of a page. It holds the one thing that the page is about, and the next step."""
    return f'<div class="band"><div class="in">{body}</div></div>'


def alert(heading: str, body: str) -> str:
    """Goes above the band, so that it is read first."""
    shown = alert_box(text(heading), text(body))
    return f'<div class="alert" role="alert"><div class="in">{shown}</div></div>'


def made_up_note(run_is_made_up: bool) -> str:
    return "<small>Made up</small>" if run_is_made_up else ""


def title_of_task(task_id: str) -> str:
    """A run can be older than the tasks there are now."""
    return title_of(task_id) if task_id in known_tasks() else task_id


def skills_of(run: Run) -> str:
    return " or ".join(setup.label for setup in run.setups if setup.skill)


def name_of_model(name: str, is_made_up: bool) -> str:
    return "Free stand-in" if is_made_up else name


def host(model: Model) -> str:
    return model.address.partition("://")[2].partition("/")[0]


def day(run: Run) -> str:
    return _day(datetime.fromisoformat(run.created))


def day_of(run_id: str) -> str:
    """The name of a run starts with the time it was made. A folder can have any other name."""
    try:
        return _day(datetime.strptime(run_id[:15], "%Y%m%d-%H%M%S"))
    except ValueError:
        return run_id


def _day(made: datetime) -> str:
    return f"{made.day} {made:%B %Y, %H:%M}"
