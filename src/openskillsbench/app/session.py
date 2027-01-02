"""What the app knows while it is open. The API keys are only here, and go when it closes."""

from __future__ import annotations

import os
import secrets
import threading
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, field, replace
from pathlib import Path

from openskillsbench import runs, sandbox
from openskillsbench.app import form
from openskillsbench.app.comparison import Comparison
from openskillsbench.app.form import FormError, Offer, Values, Wanted
from openskillsbench.app.library import (
    PastRun,
    Standing,
    baselines,
    installed_skills,
    measured,
    past_runs,
)
from openskillsbench.app.ranking import Ranking
from openskillsbench.compare import Preview, check_answers, check_ready, make_order, preview
from openskillsbench.model import Limits, Model, Skill, UserError
from openskillsbench.page import has_new_look
from openskillsbench.report import write_results
from openskillsbench.results import make_setups
from openskillsbench.skills import check_skill
from openskillsbench.tasks import Kind, kind_of, load_task

STOP_SECONDS = 60.0
RANKING_SECONDS = 120.0
MEASURE_FIRST = "Tick “Only without a skill” to measure it first."
BUSY = "Another comparison is running. Wait for it, or stop it first."


@dataclass(frozen=True, slots=True)
class Ready:
    """A comparison that was checked and shown with its cost, and can be started once."""

    id: str
    plan: Preview
    # Left out of anything that prints this, such as an error.
    key: str | None = field(repr=False)


class Session:
    def __init__(self, root: Path, home: Path, show: Callable[[str], bool]) -> None:
        self.root = root
        self.home = home
        self.back = ""
        self.values: Values | None = None
        self.ready: Ready | None = None
        self.current: Comparison | None = None
        self._show = show
        self._keys: dict[str, str] = {}
        self._rankings: dict[str, Ranking] = {}
        self._lock = threading.Lock()

    @property
    def is_busy(self) -> bool:
        return self.current is not None and not self.current.is_over

    def past(self) -> tuple[PastRun, ...]:
        return past_runs(self.root)

    def offer(self, past: tuple[PastRun, ...]) -> Offer:
        used = (it.run.settings.model for it in past if it.run and not it.run.stand_in)
        skills = installed_skills(self.home)
        return form.make_offer(skills, used, measured(past), baselines(past))

    def key_source(self, model: Model) -> str:
        """Where the key of this model comes from, in words for the page."""
        if not model.key_variable:
            return "Needs no key"
        if model.address in self._keys:
            return "Your key is kept until you close the app"
        if os.environ.get(model.key_variable, "").strip():
            return f"Uses the key in {model.key_variable}"
        return "Needs your API key"

    def values_for(self, offer: Offer, past: tuple[PastRun, ...], run_id: str) -> Values:
        """What the form shows first: the run asked for, what was typed last, or the last run.

        The last run lends its model and limits. Its skills are chosen again, or the same two
        would be compared again by mistake.
        """
        if not run_id and self.values:
            return self.values
        known = (it.run for it in past if it.run and run_id in ("", it.id))
        run = next(known, None)
        if run is None:
            return form.first_values(offer)
        only = self.current.plan.only if self.current and self.current.run == run else None
        filled = form.fill(run.settings, offer, made_up=run.stand_in, only=only)
        return filled if run_id else form.without_skills(filled)

    def check(self, values: Values) -> Ready:
        """Check everything that can be known before it starts, and keep it ready to start."""
        offer = self.offer(self.past())
        self.values = {name: given for name, given in values.items() if name != "key"}
        if given := form.typed_key(values, offer):
            address, key = given
            self._keys[address] = key
        wanted = form.read(values, offer, Path.cwd())
        found_key = None if wanted.made_up else self._key(wanted.settings.model)
        self.ready = Ready(secrets.token_urlsafe(9), self._plan(wanted), found_key)
        return self.ready

    def _key(self, model: Model) -> str | None:
        if not model.key_variable:
            return None
        key = self._keys.get(model.address) or os.environ.get(model.key_variable, "").strip()
        if not key:
            host = form.host_of(model)
            raise FormError({"key": f"Type the API key for {host}, or choose the free stand-in."})
        return key

    def _plan(self, wanted: Wanted) -> Preview:
        settings, only = wanted.settings, wanted.only
        setups = make_setups(_skills(settings.skills))
        try:
            task = load_task(settings.task, settings.problems)
            check_ready(task, settings.runs, only)
        except UserError as error:
            fields = {Kind.PROBLEMS: "part", Kind.FIXES: "part"}
            must_measure = "--no-skill-only" in str(error)
            said = f"{error.problem} {MEASURE_FIRST}" if must_measure else error.problem
            raise FormError({fields.get(kind_of(settings.task), "task"): said}) from None
        try:
            sandbox.check_docker()
            if not wanted.made_up:
                check_answers(settings.model)
            order = make_order(settings, setups, task, made_up=wanted.made_up)
            return preview(order, runs.find_unfinished(self.root, order), only)
        except UserError as error:
            raise FormError({"form": error.problem}) from None

    def start(self, plan_id: str) -> None:
        """Start what was shown last. A second press of the same button does nothing."""
        with self._lock:
            if self.is_busy:
                raise UserError(BUSY)
            ready = self.ready
            if ready is None or ready.id != plan_id:
                return
            self.ready = None
            self._begin(ready.plan, ready.key)

    def go_on(self, values: Values) -> None:
        """Do the rest of the comparison that was stopped, perhaps with other limits."""
        with self._lock:
            before = self.current
            if before is None or not before.is_over:
                return
            order, found = before.plan.order, before.run
            total, each = form.read_limits(values)
            limits = Limits(total, each, order.settings.limits.review_minutes)
            order = replace(order, settings=replace(order.settings, limits=limits))
            self._begin(preview(order, found, before.plan.only), before.key)

    def _begin(self, plan: Preview, key: str | None) -> None:
        self.current = Comparison(self.root, plan, key)
        self.current.start()

    def stop(self) -> None:
        if self.current:
            self.current.stop()

    def find(self, run_id: str) -> PastRun | None:
        return next((it for it in self.past() if it.id == run_id), None)

    def rank(self, past: PastRun) -> str:
        """The address where the pages of this run are ranked. It is opened once."""
        if past.run is None or past.standing is not Standing.TO_RANK:
            raise UserError("There is nothing to rank here. See the list for what comes next.")
        with self._lock:
            open_one = self._rankings.get(past.id)
            if open_one and open_one.address and not open_one.is_over:
                return open_one.address
            ranking = Ranking(past.run, self.back)
            self._rankings[past.id] = ranking
            return ranking.open(RANKING_SECONDS)

    def is_writing(self, past: PastRun) -> bool:
        ranking = self._rankings.get(past.id)
        return ranking is not None and ranking.is_writing

    def open_results(self, past: PastRun) -> tuple[Path, bool]:
        """Show the results in a tab of their own. They are a file, so that you can keep them."""
        if past.standing is Standing.TO_RANK:
            raise UserError("Rank the pages first. The results would give their makers away.")
        if self.is_running(past):
            raise UserError("This comparison still runs. Its results come when it is done.")
        if past.run and past.standing is not Standing.CHANGED:
            _bring_up_to_date(past.run, past.page)
        if not past.page.exists():
            raise UserError(past.problem or "This comparison has no results to open.")
        return past.page, self._show(past.page.resolve().as_uri())

    def is_running(self, past: PastRun) -> bool:
        run = self.current.run if self.current and self.is_busy else None
        return run is not None and run.id == past.id

    def close(self) -> None:
        """Stop everything, and wait until nothing is left in Docker."""
        open_ones: list[Comparison | Ranking] = [*self._rankings.values()]
        if self.current:
            open_ones.append(self.current)
        for one in open_ones:
            one.stop()
        for one in open_ones:
            one.wait(STOP_SECONDS)


def _skills(folders: tuple[Path, Path]) -> tuple[Skill, Skill]:
    errors, skills = {}, []
    for name, folder in zip(("skill_a", "skill_b"), folders, strict=True):
        try:
            skills.append(check_skill(folder))
        except UserError as error:
            errors[name] = error.problem
    if errors:
        raise FormError(errors)
    return skills[0], skills[1]


def _bring_up_to_date(run: runs.Run, page: Path) -> None:
    if _is_older(page, run.folder):
        _write(run)
    elif not has_new_look(page):
        # The numbers on it are still right, so it can also stay as it is.
        with suppress(UserError):
            _write(run)


def _write(run: runs.Run) -> None:
    write_results(run, load_task(run.settings.task, run.settings.problems))


def _is_older(page: Path, folder: Path) -> bool:
    """Whether something was finished after the results were written."""
    if not page.exists():
        return True
    parts = (*folder.glob("reviews/*/review.json"), *folder.glob("choices.json"))
    return any(part.stat().st_mtime > page.stat().st_mtime for part in parts)
