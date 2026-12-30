"""The page of the comparison that runs now, and the list of all comparisons."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from html import escape

from openskillsbench.app.comparison import Comparison, Phase
from openskillsbench.app.lanes import lanes_html, lanes_of
from openskillsbench.app.layout import (
    Frame,
    alert,
    day,
    day_of,
    document,
    made_up_note,
    skills_of,
    text,
    title_of_task,
)
from openskillsbench.app.library import PastRun, Standing
from openskillsbench.compare import Step
from openskillsbench.look import alert_box
from openskillsbench.model import BriefSet, LimitError, Outcome
from openskillsbench.results import duration, money
from openskillsbench.runs import Order, Run

HEADINGS = {
    Phase.PREPARING: "Getting the sandbox ready",
    Phase.RUNNING: "Comparing",
    Phase.STOPPING: "Stopping",
    Phase.WRITING: "Writing the results",
    Phase.DONE: "The results are ready",
    Phase.STOPPED: "Stopped",
    Phase.FAILED: "It could not go on",
}
TO_RANK = "The pages are ready for you to rank"
NOTES = {
    Phase.PREPARING: "The first time takes a few minutes. After that, a few seconds.",
    Phase.RUNNING: "You can close this page. It goes on while the app is open in the terminal.",
    Phase.STOPPING: "The try that was running is left out. What was finished before it is saved.",
    Phase.WRITING: "This takes a moment.",
    Phase.STOPPED: "What is finished is saved. Going on does not repeat it.",
}


def state_of(current: Comparison) -> dict[str, str]:
    """The parts of the page that change while it runs, by the id of their place."""
    order = current.plan.order
    limit = money(order.settings.limits.total_usd)
    spent = money(current.spent_usd)
    is_made_up = order.stand_in
    used = "Nothing to pay" if order.settings.model.is_free else f"{spent} used of {limit}"
    trying = ""
    if current.phase is Phase.RUNNING and current.done < current.size:
        took = duration(time.monotonic() - current.try_started)
        trying = f"Number {current.done + 1} has run for {took}"
    return {
        "done": f"{current.done} of {current.size} done",
        "spent": f"{spent} of made-up cost" if is_made_up else used,
        "trying": trying,
        "lanes": lanes_html(
            lanes_of(
                current.plan,
                current.run,
                has_started=True,
                is_running=current.phase is Phase.RUNNING,
            )
        ),
        "steps": "".join(_step(step) for step in reversed(current.steps)),
    }


def _step(step: Step) -> str:
    ended = "" if step.outcome is Outcome.FINISHED else f"Stopped: {step.outcome}"
    cost = "" if step.cost_usd is None else money(step.cost_usd)
    return f"""<li><b>{step.done}</b><span>{text(step.what)}</span><span>{text(ended)}</span>
<span>{duration(step.seconds)}</span><span>{cost}</span></li>"""


def now_page(frame: Frame, current: Comparison, errors: Mapping[str, str] | None = None) -> str:
    phase, order, parts = current.phase, current.plan.order, state_of(current)
    model = "Free stand-in" if order.stand_in else order.settings.model.name
    is_to_rank = phase is Phase.DONE and isinstance(order.task, BriefSet)
    heading = TO_RANK if is_to_rank else HEADINGS[phase]
    note = f" {NOTES[phase]}" if phase in NOTES else ""
    about = "".join(f'<p class="help">{line}</p>' for line in _about(order))
    lost = alert_box(
        "The app does not answer",
        "If you closed it in the terminal, start it again and go on from My runs.",
    )
    body = f"""{_problem(current)}<div class="alert" role="alert" id="lost" hidden>
<div class="in">{lost}</div></div>
<div id="live" data-phase="{phase}" data-from="{frame.home}now/state"
{"" if current.is_over else "data-busy"} class="in split"><div>
<h1 class="huge"><span id="done" role="status">{parts["done"]}</span></h1>
<p class="lead"><strong>{heading}.</strong>{note}</p></div>
<section class="side step" aria-labelledby="names"><h2 id="names">{text(skills_of(order))}</h2>
<dl class="facts"><div><dt>Task</dt><dd>{text(order.task.title)}</dd></div>
<div><dt>Model</dt><dd>{text(model)}</dd></div>
<div><dt>Spent</dt><dd class="spent" id="spent">{parts["spent"]}</dd></div></dl>
{_actions(frame, current, errors or {})}{about}</section>
<div><div id="lanes">{parts["lanes"]}</div><p class="quiet" id="trying">{parts["trying"]}</p>
<section class="more-about" aria-labelledby="tries">
<h2 id="tries">Finished, the last one first</h2>
<ol class="steps" id="steps" data-empty="Nothing yet.">{parts["steps"]}</ol></section>
</div></div>"""
    return document(frame, heading, body, here="now")


def _about(order: Order) -> Iterator[str]:
    if isinstance(order.task, BriefSet):
        yield "Who made which page, and at what cost, stays hidden until you have ranked them."
    if order.stand_in:
        yield "Everything here is made up, and nothing is spent."


def _problem(current: Comparison) -> str:
    if current.problem is None:
        return ""
    if isinstance(current.problem, LimitError):
        return alert("A limit is reached", current.problem.problem)
    return alert("Why it stopped", current.problem.problem)


def _actions(frame: Frame, current: Comparison, errors: Mapping[str, str]) -> str:
    phase, run = current.phase, current.run
    if phase in (Phase.PREPARING, Phase.RUNNING):
        return f"""<form method="post" action="{frame.home}stop"><button>Stop</button></form>"""
    if not current.is_over:
        return ""
    if phase is Phase.DONE and run:
        return _open(frame, run.id, isinstance(current.plan.order.task, BriefSet), "go")
    change = f"{frame.home}?from={run.id}" if run else frame.home
    return f"""<form method="post" action="{frame.home}go-on" novalidate>
{_limits(current, errors)}<button class="go">Go on</button></form>
<a class="button" href="{change}">Change the settings</a>"""


def _limits(current: Comparison, errors: Mapping[str, str]) -> str:
    """Ask for a new limit only when one was reached. The other values go along unseen."""
    limits, problem = current.plan.order.settings.limits, current.problem
    reached = problem.limit if isinstance(problem, LimitError) else ""
    labels = {"total": "New limit in total, in $", "per_review": "New limit for each try, in $"}
    values = {"total": limits.total_usd, "per_review": limits.review_usd}
    fields = ""
    for name, value in values.items():
        if name != reached:
            fields += f'<input type="hidden" name="{name}" value="{value:g}">'
            continue
        wrong = errors.get(name, "")
        note = f'<p class="wrong" id="{name}-wrong" role="alert">{text(wrong)}</p>' if wrong else ""
        state = f' aria-invalid="true" aria-describedby="{name}-wrong"' if wrong else ""
        fields += f"""<div class="field"><label for="{name}">{labels[name]}</label>
<input id="{name}" name="{name}" value="{value:g}" type="number" min="0" step="any"{state}>{note}
</div>"""
    return fields


def _open(frame: Frame, run_id: str, must_rank: bool, look: str = "") -> str:
    place = f"{frame.home}runs/{escape(run_id)}"
    if must_rank:
        return f'<a class="button {look}" href="{place}/rank">Rank the pages</a>'
    return f"""<form method="post" action="{place}/open">
<button class="{look}">Open the results</button></form>"""


def runs_page(
    frame: Frame,
    past: tuple[PastRun, ...],
    folder: str,
    standing: Callable[[PastRun], str],
    note: str = "",
) -> str:
    """`standing` says "running" or "writing" for a run that is busy right now."""
    old = [it for it in past if it.run is None]
    is_ready = {it.id: it.standing is Standing.FINISHED and not standing(it) for it in past}
    groups = (("open", "Still open", False), ("ready", "Finished", True))
    runs = "".join(
        _group(
            name,
            heading,
            [
                _row(frame, it, it.run, standing(it))
                for it in past
                if it.run and is_ready[it.id] is wanted
            ],
        )
        for name, heading, wanted in groups
    )
    top = "<h1>My runs</h1>"
    if not past:
        top = f"""<h1>No comparisons yet</h1><p class="lead">A free one takes a few minutes and
shows how it all works.</p>
<p class="actions"><a class="button go" href="{frame.home}">Set one up</a></p>"""
    is_writing = any(standing(it) == "writing" for it in past)
    refresh = '<div data-again="2000"></div>' if is_writing else ""
    body = f"""{note}<div class="in list">{top}{runs}{_old(frame, old)}
<p class="quiet saved">Saved in <code>{text(folder)}</code></p>{refresh}</div>"""
    return document(frame, "My runs", body, here="runs")


def _group(name: str, heading: str, rows: Sequence[str]) -> str:
    if not rows:
        return ""
    return f"""<section class="{name}" aria-labelledby="{name}"><h2 id="{name}">{heading}</h2>
<ul class="runs">{"".join(rows)}</ul></section>"""


def _row(frame: Frame, past: PastRun, run: Run, busy: str) -> str:
    """What came out of it is the first thing to read, and what was compared comes after it."""
    model = run.settings.model
    thinking = f", {model.thinking} thinking" if model.thinking else ""
    name = "the free stand-in" if run.stand_in else model.name
    said, action = _what_next(frame, past, busy)
    is_live = ' class="live"' if busy == "running" else ""
    return f"""<li><p class="when">{day(run)}</p>
<div><h3{is_live}>{said or text(past.answer) or "Finished"}</h3>
<p class="quiet">{text(skills_of(run))}. {text(title_of_task(run.settings.task))}, with
<span class="whole">{text(name)}{thinking}.</span> {made_up_note(run.stand_in)}</p></div>
<p class="cost">{money(past.spent_usd)}</p><div>{action}</div></li>"""


def _old(frame: Frame, old: Sequence[PastRun]) -> str:
    """Runs that cannot go on stay out of the way, but their results can still be read."""
    if not old:
        return ""
    rows = "".join(
        f"""<li><div><h3>{text(day_of(it.id))}</h3><p class="quiet">{text(it.problem)}</p></div>
<div>{_open(frame, it.id, must_rank=False) if it.page.exists() else ""}</div></li>"""
        for it in old
    )
    many = "1 run that cannot go on" if len(old) == 1 else f"{len(old)} runs that cannot go on"
    return f"""<details class="fold old"><summary><h2>{many}</h2>
<span>Made by another version, or damaged</span></summary><ul class="runs">{rows}</ul></details>"""


def _what_next(frame: Frame, past: PastRun, busy: str) -> tuple[str, str]:
    """What the list says about a run, unless it has an answer, and what you can do with it."""
    done = f"{past.done} of {len(past.run.plan) if past.run else 0} done"
    if busy == "running":
        action = f'<a class="button go" href="{frame.home}now">See how far it is</a>'
        return f"Running now, {done}", action
    if busy == "writing":
        return "Writing the results", ""
    if past.standing is Standing.CHANGED:
        results = _open(frame, past.id, must_rank=False) if past.page.exists() else ""
        return f"{done}. Its task has changed since, so it cannot go on.", results
    if past.standing is Standing.UNFINISHED:
        place = f"{frame.home}?from={escape(past.id)}"
        results = _open(frame, past.id, must_rank=False, look="link") if past.page.exists() else ""
        return (
            f"Not finished, {done}",
            f'<a class="button" href="{place}">Go on</a>{results}',
        )
    if past.standing is Standing.TO_RANK:
        return "Ready for you to rank", _open(frame, past.id, True, "go")
    return "", _open(frame, past.id, must_rank=False)
