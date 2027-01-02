"""The page that sets up a comparison."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from html import escape
from pathlib import Path

from openskillsbench.app.fit import words_of
from openskillsbench.app.form import (
    CAN_BE_MEASURED,
    LOCAL,
    OTHER,
    STAND_IN,
    Offer,
    OfferedTask,
    Part,
    Values,
    first,
    model_id,
)
from openskillsbench.app.layout import Frame, alert, document, host, text
from openskillsbench.app.library import Baseline, Measured
from openskillsbench.fixes.page import BUGS
from openskillsbench.look import WARNING, icon
from openskillsbench.model import Model
from openskillsbench.problems.page import PROBLEMS
from openskillsbench.settings import THINKING
from openskillsbench.tasks import Kind

HERE = Path(__file__).parent
ARROW = '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="m4 7 6 6 6-6"/></svg>'
SCRIPTS = ("skill_picker.js", "setup_form.js", "summary.js")
SCRIPT = "".join((HERE / name).read_text() for name in SCRIPTS)
# In the order they are shown.
KINDS = {
    Kind.DESIGNS: ("Design", "You rank the pages, with their makers hidden."),
    Kind.BUGS: ("Code review", "It counts the planted bugs that each one finds."),
    Kind.FIXES: ("Debugging", "Hidden tests check every fix."),
    Kind.PROBLEMS: ("Programming", "Hidden tests check every solution."),
}
# What the parts of a task are called.
PARTS = {Kind.DESIGNS: "Briefs", Kind.FIXES: "Bugs", Kind.PROBLEMS: "Problems"}
# What a model does with the parts of a task, and what they are called in a sentence.
DONE = {Kind.BUGS: "found", Kind.FIXES: "fixed", Kind.PROBLEMS: "solved"}
COUNTED = {Kind.BUGS: "bugs", Kind.FIXES: "bugs", Kind.PROBLEMS: "problems"}
CHOOSE = "Choose a skill"
# How often to try each part once it is known which ones a model gets wrong.
REPEATS = {Kind.FIXES: BUGS.runs, Kind.PROBLEMS: PROBLEMS.runs}
PRICES = (
    ("price_input", "Input"),
    ("price_cache_write", "Written to cache"),
    ("price_cache_read", "Read from cache"),
    ("price_output", "Output"),
)


class _Fields:
    """Draws fields with what was typed and what is wrong. The first wrong one gets the focus."""

    def __init__(self, values: Values, errors: Mapping[str, str]) -> None:
        self.values = values
        self._errors = errors
        self._has_focus = False

    def text(self, name: str, label: str, more: str = "", help_text: str = "") -> str:
        value = escape(first(self.values, name))
        notes = self._notes(name, help_text)
        return f"""<div class="field"><label for="{name}">{label}</label>
<input id="{name}" name="{name}" value="{value}" {more}{self._state(name, help_text)}>
{notes}</div>"""

    def skill(self, name: str, label: str, help_text: str = "", choose: str = CHOOSE) -> str:
        """A dropdown that you can search. The script of this page turns it into one."""
        value = escape(first(self.values, name))
        return f"""<div class="field"><label for="{name}">{label}</label>
<div class="drop"><input id="{name}" name="{name}" value="{value}" list="installed"
autocomplete="off" spellcheck="false" placeholder="{choose}"{self._state(name, help_text)}>
<button type="button" tabindex="-1" aria-label="Show every skill" hidden>{ARROW}</button></div>
{self._notes(name, help_text)}</div>"""

    def number(self, name: str, label: str, help_text: str = "", step: str = "any") -> str:
        kind = f'type="number" inputmode="decimal" min="0" step="{step}" '
        return self.text(name, label, kind, help_text)

    def key(self, label: str, help_text: str) -> str:
        """Never filled in again: a key stays out of every page."""
        kind = 'type="password" autocomplete="off" spellcheck="false" '
        return f"""<div class="field"><label for="key">{label}</label>
<input id="key" name="key" {kind}{self._state("key", help_text)}>{self._notes("key", help_text)}
</div>"""

    def choice(
        self,
        name: str,
        value: str,
        body: str,
        more: str = "",
        *,
        needs_key: bool = True,
        marks: str = "",
        note: str = "",
    ) -> str:
        """One of several, with what belongs to it. That shows only while it is chosen.

        `marks` are more attributes for the script. A `note` is always in view, below the choice.
        """
        checked = " checked" if first(self.values, name) == value else ""
        checked += ("" if needs_key else " data-no-key") + marks
        inside = f'<div class="more">{more}</div>' if more else ""
        if note:
            note_id = f"{name}-{escape(value)}-note"
            checked += f' aria-describedby="{note_id}"'
            inside = f'<div class="note" id="{note_id}">{icon(WARNING)}{note}</div>{inside}'
        return f"""<div class="choice"><label class="pick"><input type="radio" name="{name}"
value="{escape(value)}"{checked}><span>{body}</span></label>{inside}</div>"""

    def tick(self, name: str, value: str, body: str) -> str:
        checked = " checked" if value in self.values.get(name, ()) else ""
        return f"""<label class="tick"><input type="checkbox" name="{name}"
value="{escape(value)}"{checked}><span>{body}</span></label>"""

    def select(self, name: str, label: str, options: Mapping[str, str], help_text: str) -> str:
        chosen = first(self.values, name)
        items = "".join(
            f'<option value="{escape(value)}"{" selected" if value == chosen else ""}>'
            f"{text(words)}</option>"
            for value, words in options.items()
        )
        return f"""<div class="field"><label for="{name}">{label}</label>
<div class="drop"><select id="{name}" name="{name}"{self._state(name, help_text)}>{items}
</select>{ARROW}</div>
{self._notes(name, help_text)}</div>"""

    def fold(self, heading: str, says: str, body: str, holds: Iterable[str], look: str = "") -> str:
        """A part that stays closed unless something in it is wrong. A script fills in `says`."""
        is_open = " open" if any(name in self._errors for name in holds) else ""
        return f"""<details class="fold {look}" data-says="{says}"{is_open}><summary>
<b>{heading}</b> <span></span></summary>{body}</details>"""

    def error(self, name: str) -> str:
        """For a group of choices, which has no single field to put it at."""
        said = self._errors.get(name)
        return f'<p class="wrong" id="{name}-wrong" role="alert">{text(said)}</p>' if said else ""

    def _state(self, name: str, help_text: str) -> str:
        notes = [f"{name}-wrong"] if name in self._errors else []
        notes += [f"{name}-help"] if help_text else []
        described = f' aria-describedby="{" ".join(notes)}"' if notes else ""
        if name not in self._errors:
            return described
        focus = "" if self._has_focus else " autofocus"
        self._has_focus = True
        return f'{described} aria-invalid="true"{focus}'

    def _notes(self, name: str, help_text: str) -> str:
        shown = f'<p class="help" id="{name}-help">{help_text}</p>' if help_text else ""
        return self.error(name) + shown


def form_page(
    frame: Frame,
    offer: Offer,
    values: Values,
    key_source: Callable[[Model], str],
    errors: Mapping[str, str] | None = None,
) -> str:
    fields = _Fields(values, errors or {})
    problem = ""
    if errors:
        said = errors.get("form", "Something in the form needs another look. It is marked below.")
        problem = alert("This cannot start yet", said)
    body = f"""{problem}<form class="in split" method="post" action="{frame.home}check" novalidate>
<div><h1>Which skill is worth installing?</h1>
<p class="lead">Both do the same task, and so does the model without a skill. You see who did
better, and what it cost.</p>{_skills(fields, offer)}
{_tasks(fields, offer)}{_models(fields, offer, key_source)}</div>
{_next_step(fields)}</form>
<script nonce="{frame.nonce}">{SCRIPT}</script>"""
    return document(frame, "New comparison", body)


def _skills(fields: _Fields, offer: Offer) -> str:
    options = "".join(
        f'<option value="{escape(skill.label)}" data-about="{escape(skill.about)}" '
        f'data-fits="{words_of(skill.kinds)}">'
        for skill in offer.skills
    )
    count = len(offer.skills)
    found = f"Type to search the {count} skills on this computer, or paste a folder."
    help_text = found if count else "Paste the folder that holds its SKILL.md."
    task = next((it for it in offer.tasks if it.id == first(fields.values, "task")), None)
    choose = _choose(task.kind) if task else CHOOSE
    return f"""<div class="lanes"><div class="lane">
{fields.skill("skill_a", "First skill", help_text, choose)}</div>
<div class="lane">{fields.skill("skill_b", "Second skill", choose=choose)}</div>
<div class="lane none"><p class="name">No skill</p><p>The same model on its own. It is always
there, to show if a skill helps at all.</p></div></div>
<datalist id="installed">{options}</datalist>
<template id="misfit-sign">{icon(WARNING)}</template>"""


def _choose(kind: Kind) -> str:
    return f"Choose a {_kind_name(kind)} skill"


def _kind_name(kind: Kind) -> str:
    """Such as "code review", to put in a sentence."""
    return KINDS[kind][0].lower()


def _task_marks(task: OfferedTask) -> str:
    """What the script needs to say which skills fit this task, and which do not seem to."""
    name = _kind_name(task.kind)
    misfit = f"By its name and description, this does not look like a {name} skill."
    return (
        f' data-kind="{task.kind}" data-choose="{_choose(task.kind)}"'
        f' data-fitting="look like {name} skills" data-fitting-one="looks like a {name} skill"'
        f' data-misfit="{misfit}"'
    )


def _next_step(fields: _Fields) -> str:
    """Stays in view beside the choices. A script fills in what is chosen so far."""
    chosen = "".join(
        f'<div><dt>{name}</dt><dd data-chosen="{what}"></dd></div>'
        for name, what in (("Skills", "skills"), ("Task", "task"), ("Model", "model"))
    )
    return f"""<section class="side step" aria-labelledby="next">
<div class="so-far"><h2 id="next">Your comparison</h2>
<dl class="facts" hidden>{chosen}</dl>{_extra(fields)}</div>
<div class="last">{fields.number("total", "Spend at most, in $")}
<button class="go">See the cost</button>
<p class="help">Nothing starts yet. You see the cost first.</p></div></section>"""


def _tasks(fields: _Fields, offer: Offer) -> str:
    groups = ""
    for kind, (heading, about) in KINDS.items():
        choices = "".join(
            fields.choice(
                "task",
                task.id,
                text(task.title),
                _about_task(fields, task),
                marks=_task_marks(task),
                note=_too_easy(task),
            )
            for task in offer.tasks
            if task.kind is kind
        )
        groups += f"""<div class="kind" role="group" aria-labelledby="{kind}">
<div><h3 id="{kind}">{heading}</h3><p>{about}</p></div><div>{choices}</div></div>"""
    return f"""<fieldset class="ask"><legend><h2>What should they do?</h2></legend>
{fields.error("task")}
<div class="kinds">{groups}</div></fieldset>"""


def _about_task(fields: _Fields, task: OfferedTask) -> str:
    if task.kind is Kind.DESIGNS:
        return _parts(fields, task)
    alone = fields.tick(
        "only", task.id, "Only without a skill, to see first how hard this is for the model"
    )
    if task.kind not in CAN_BE_MEASURED:
        return alone
    return _rounds(task) + _parts(fields, task) + alone


def _too_easy(task: OfferedTask) -> str:
    """Said before the task is chosen: finding it out again would cost money."""
    said = "".join(f"<p>{_easy_words(task.kind, it)}</p>" for it in task.too_easy)
    return f"<div>{said}</div>" if said else ""


def _easy_words(kind: Kind, baseline: Baseline) -> str:
    done, counted, most = DONE.get(kind, "found"), COUNTED.get(kind, "bugs"), baseline.most
    found = round(baseline.found, 1)
    if baseline.found >= most:
        how_many = f"all {most} {counted}"
    elif found >= most:
        how_many = f"nearly all {most} {counted} on average"
    else:
        how_many = f"{found:g} of the {most} {counted} on average"
    if kind is not Kind.BUGS:
        tries = "first round"
    else:
        tries = "one review" if baseline.tries == 1 else f"{baseline.tries} reviews"
    where = f"{tries} by the makers of openskillsbench" if baseline.is_ours else f"your {tries}"
    model = text(baseline.model)
    return f"<b>Too easy for {model}:</b> without a skill, it {done} {how_many}, in {where}."


def _rounds(task: OfferedTask) -> str:
    """Say what to do first. After that round, offer to compare skills on what it found."""
    if task.measured:
        return "".join(_second_round(task, it) for it in task.measured)
    if task.too_easy:
        return ""  # Its note says what the first round found.
    return f"""<p>Nobody knows yet which {PARTS[task.kind].lower()} your model gets wrong. The first
round finds out, without a skill. Then you compare skills on only those.</p>"""


def _second_round(task: OfferedTask, found: Measured) -> str:
    count, repeats = len(found.wrong), REPEATS[task.kind]
    ids = escape(" ".join(f"{task.id}/{name}" for name in found.wrong))
    return f"""<div class="round-two"><p>Without a skill, {text(found.model)} got {count} of these
{len(task.parts)} wrong. That is where a skill can help.</p>
<button type="button" data-tick="{ids}" data-runs="{repeats}" hidden>Compare skills on these
{count}</button><p role="status" data-done="{count} are ticked, with {repeats} repeats."></p>
</div>"""


def _parts(fields: _Fields, task: OfferedTask) -> str:
    heading = PARTS[task.kind]
    is_chosen = first(fields.values, "task") == task.id
    error = fields.error("part") if is_chosen else ""
    if task.missing:
        return error or f'<p class="missing">{text(task.missing)}</p>'
    ticks = "".join(
        fields.tick("part", f"{task.id}/{part.id}", _about_part(part)) for part in task.parts
    )
    body = f"""{error}<p class="quick"><button type="button" data-tick="*" hidden>Tick all</button>
<button type="button" data-tick="" hidden>Tick none</button></p>
<div class="ticks" role="group" aria-label="{heading}">{ticks}</div>"""
    return fields.fold(heading, "{part}", body, ("part",) if is_chosen else ())


def _about_part(part: Part) -> str:
    return text(part.title) + (f" <small>{text(part.note)}</small>" if part.note else "")


def _models(fields: _Fields, offer: Offer, key_source: Callable[[Model], str]) -> str:
    free = "<strong>Free stand-in</strong>Made-up answers and costs, to see how it all works."
    known = "".join(
        fields.choice(
            "model",
            model_id(model),
            f"<strong>{text(model.name)}</strong>{text(host(model))}. {text(key_source(model))}.",
            f'<p class="help">{_prices(model)}</p>',
            needs_key=bool(model.key_variable),
        )
        for model in offer.models
    )
    local = "<strong>A model on this computer</strong>Free. It needs no key, only time."
    other = "<strong>Another model</strong>From any provider with an address in Anthropic’s format."
    key = fields.key(
        "API key",
        "Leave it empty if the model already has one. It goes only to the address of the model, is "
        "never saved, and is gone when you close the app.",
    )
    return f"""<fieldset class="ask"><legend><h2>Which model does the work?</h2></legend>
{fields.error("model")}<div class="models">
{fields.choice("model", STAND_IN, free, needs_key=False)}{known}
{fields.choice("model", LOCAL, local, _local_model(fields), needs_key=False)}
{fields.choice("model", OTHER, other, _other_model(fields))}
<div class="for-key">{key}</div></div></fieldset>"""


def _local_model(fields: _Fields) -> str:
    address = fields.text(
        "local_address",
        "Address",
        'spellcheck="false" placeholder="http://localhost:11434" ',
        "Ollama uses port 11434, LM Studio 1234 and llama.cpp 8080.",
    )
    name = fields.text(
        "local_name", "Name of the model", 'spellcheck="false" ', "As that program lists it."
    )
    context = fields.number(
        "context",
        "Context, in tokens",
        "The same number that the model was started with. It must be 64000 or more.",
        "1",
    )
    return f"""<p>Start the model first, in a program that offers Anthropic’s format, such as
Ollama, LM Studio or llama.cpp. It is slower than a provider, so give each try more minutes under
“More settings”.</p><div class="fields">{address}{name}{context}</div>"""


def _other_model(fields: _Fields) -> str:
    prices = "".join(fields.number(name, label) for name, label in PRICES)
    ways = {"x-api-key": "As x-api-key", "bearer": "As a bearer token"}
    address = fields.text("address", "Address", 'spellcheck="false" placeholder="https://" ')
    way = fields.select(
        "send_key_as", "How the key is sent", ways, "The provider’s documents say which."
    )
    return f"""<div class="fields">{address}
{fields.text("name", "Name of the model", 'spellcheck="false" ')}{way}
<fieldset><legend>Prices in $ per million tokens</legend><div class="fields">{prices}</div>
<p class="help">If the provider names no price for the cache, type its input price there.</p>
</fieldset></div>"""


def _prices(model: Model) -> str:
    if model.is_free:
        return "It has no price, so nothing is spent."
    it = model.prices
    return (
        f"$ per million tokens: {it.input:g} input, {it.cache_write:g} written to cache, "
        f"{it.cache_read:g} read from cache, {it.output:g} output."
    )


def _extra(fields: _Fields) -> str:
    levels: dict[str, str] = {level: level.capitalize() for level in THINKING}
    runs = fields.number("runs", "Repeats", "More cost more, and give a clearer answer.", "1")
    thinking = fields.select(
        "thinking", "Thinking", {"": "Claude Code decides", **levels}, "Low costs the least."
    )
    each = fields.number("per_review", "Each try: at most, in $")
    minutes = fields.number("minutes", "Each try: at most, in minutes")
    body = f'<div class="fields">{runs}{thinking}{each}{minutes}</div>'
    says = (
        "Repeats: {runs}. Thinking: {thinking}. "
        "Each try: up to ${per_review} and {minutes} minutes."
    )
    return fields.fold(
        "More settings", says, body, ("runs", "thinking", "per_review", "minutes"), "extra"
    )
