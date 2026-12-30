"""The page that says what a comparison will cost and do, before it starts."""

from __future__ import annotations

from collections.abc import Iterator
from html import escape

from openskillsbench.app.lanes import lanes_html, lanes_of
from openskillsbench.app.layout import Frame, day, document, host, name_of_model, text
from openskillsbench.compare import Preview
from openskillsbench.designs.summary import fewest_rounds
from openskillsbench.model import BriefSet, CaseSet, TestedTask
from openskillsbench.page import count
from openskillsbench.problems.summary import wording_of
from openskillsbench.results import money
from openskillsbench.runs import spent


def ready_page(frame: Frame, plan: Preview, plan_id: str, *, is_busy: bool) -> str:
    steps = "".join(f"<li><p>{step}</p></li>" for step in _steps(plan))
    facts = "".join(f"<div><dt>{name}</dt><dd>{value}</dd></div>" for name, value in _facts(plan))
    body = f"""<div class="in split"><div>{_cost(plan)}</div>
<section class="side step" aria-labelledby="facts"><h2 id="facts">What you chose</h2>
<dl class="facts">{facts}</dl>{_actions(frame, plan_id, is_busy)}</section>
<div>{lanes_html(lanes_of(plan, plan.found))}
<section class="more-about" aria-labelledby="steps"><h2 id="steps">What will happen</h2>
<ol class="next">{steps}</ol></section></div></div>"""
    return document(frame, "Ready to start", body)


def _cost(plan: Preview) -> str:
    if plan.order.stand_in:
        return """<h1 class="huge">This one is free</h1>
<p class="lead">Nothing is spent: a stand-in answers, not a real model.
All results and costs that it shows are made up.</p>"""
    if plan.order.settings.model.is_free:
        return """<h1 class="huge">This one is free</h1>
<p class="lead">The model has no price, so only time is spent. A model on your own computer can
take many minutes for each try.</p>"""
    low, high = plan.cost
    limit = money(plan.order.settings.limits.total_usd)
    return f"""<h1 class="huge">About {money(low)} to {money(high)}</h1>
<p class="lead">This is a guess for what is left to do, because prices and habits of models differ.
What you can count on: it stops at {limit} in total.</p>"""


def _actions(frame: Frame, plan_id: str, is_busy: bool) -> str:
    plan = f'<input type="hidden" name="plan" value="{escape(plan_id)}">'
    start = f"""<form method="post" action="{frame.home}start">{plan}
<button class="go">Start</button></form>"""
    if is_busy:
        start = f"""<p>Another comparison is running. Wait for it, or
<a href="{frame.home}now">stop it</a> first.</p>{plan}"""
    return f"""<div class="actions">{start}
<a class="button" href="{frame.home}">Change something</a></div>"""


def _steps(plan: Preview) -> Iterator[str]:
    order, kind = plan.order, plan.kind
    names = [f"with {setup.label}" for setup in order.setups if setup.skill]
    who = "without a skill" if plan.only else f"{', '.join(names)}, and with no skill"
    each = "" if plan.only else f", {order.settings.runs} {kind.each}"
    done = f" {plan.done} are already done." if plan.done else ""
    left = f"{plan.left} {kind.tries.lower()} to do{each}"
    yield f"The model does the task {text(who)}: {left}.{done}"
    if isinstance(order.task, BriefSet):
        first_look = (
            f" This is a first look: a clear answer takes at least {fewest_rounds()} rounds."
            if plan.is_first_look
            else ""
        )
        rounds = f"{plan.rounds} round{'' if plan.rounds == 1 else 's'}"
        yield f"You rank {rounds} of three pages, without knowing who made them.{first_look}"
    elif isinstance(order.task, TestedTask):
        answer = "fix" if isinstance(order.task, CaseSet) else "solution"
        yield f"Hidden tests check every {answer}."
    else:
        yield "Each review is checked against the bugs that were planted."
    yield "You see how each one did, and what it cost."


def _facts(plan: Preview) -> Iterator[tuple[str, str]]:
    order, found = plan.order, plan.found
    limits, model = order.settings.limits, order.settings.model
    thinking = f", {model.thinking} thinking" if model.thinking else ""
    where = "" if order.stand_in else f" at {host(model)}"
    parts = ""
    if isinstance(order.task, TestedTask):
        parts = f", {count(len(order.task.problems), wording_of(order.task).part)}"
    yield "Task", text(f"{order.task.title}{parts}")
    yield "Model", text(f"{name_of_model(model.name, order.stand_in)}{where}{thinking}")
    dollars = "" if model.is_free else f"{money(limits.review_usd)} and "
    yield "Limits for each try", f"{dollars}{limits.review_minutes:g} minutes"
    if found:
        yield (
            "Goes on with",
            f"The comparison of {day(found)}, which has used {money(spent(found))} so far. "
            f"<code>{text(found.id)}</code>",
        )
