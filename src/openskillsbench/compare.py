"""Gets one comparison ready and carries it out. The command line and the app both use this."""

from __future__ import annotations

import socket
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from urllib.parse import urlsplit

from openskillsbench import runs, sandbox
from openskillsbench.designs import is_hero
from openskillsbench.designs.looks import look_at
from openskillsbench.designs.summary import fewest_rounds
from openskillsbench.model import (
    AnyTask,
    BriefSet,
    CaseSet,
    Model,
    Outcome,
    Prices,
    ProblemSet,
    Settings,
    Setup,
    SetupId,
    Task,
    TestedTask,
    Usage,
    UserError,
)
from openskillsbench.page import count
from openskillsbench.problems.summary import can_be_clear, wording_of
from openskillsbench.standin import made_up_model, stand_in
from openskillsbench.summary import BUGS_TO_COMPARE
from openskillsbench.tasks import hand_out, task_folder
from openskillsbench.verdicts import judge_saved

RUNS_FOLDER = Path("runs")
ANSWER_SECONDS = 5
# Sent in place of a key to a model that needs none. A file that holds the key is never saved, so
# this must be nothing that an agent could write.
NO_KEY = "openskillsbench-sends-no-key"


@dataclass(frozen=True, slots=True)
class Kind:
    """How one kind of task is described before it starts, with guesses of what a try uses."""

    tries: str
    each: str
    low: Usage
    high: Usage


REVIEWS = Kind(
    "Reviews",
    "for each setup",
    Usage(cache_write=50_000, cache_read=400_000, output=5_000),
    Usage(cache_write=150_000, cache_read=2_250_000, output=20_000),
)
PROBLEMS = Kind(
    "Tries",
    "for each problem and setup",
    Usage(cache_write=20_000, cache_read=60_000, output=6_000),
    Usage(cache_write=60_000, cache_read=500_000, output=45_000),
)
FIXES = replace(
    PROBLEMS,
    each="for each bug and setup",
    # Not measured yet. More reading and more test runs than for a problem, with shorter answers.
    low=Usage(cache_write=25_000, cache_read=150_000, output=6_000),
    high=Usage(cache_write=80_000, cache_read=1_500_000, output=40_000),
)
PAGES = Kind(
    "Pages",
    "for each brief and setup",
    # Six real pages used about the lower of these, and a limit had cut them short.
    Usage(cache_write=30_000, cache_read=1_500_000, output=85_000),
    Usage(cache_write=70_000, cache_read=4_000_000, output=200_000),
)
HEROES = replace(
    PAGES,
    low=Usage(cache_write=20_000, cache_read=200_000, output=12_000),
    high=Usage(cache_write=50_000, cache_read=1_500_000, output=90_000),
)


@dataclass(frozen=True, slots=True)
class Preview:
    """What a comparison would do if it started now."""

    order: runs.Order
    found: runs.Run | None
    kind: Kind
    only: SetupId | None
    done: int
    left: int

    @property
    def rounds(self) -> int:
        """How many rounds of designs the user has to judge."""
        task = self.order.task
        return len(task.briefs) * self.order.settings.runs if isinstance(task, BriefSet) else 0

    @property
    def is_first_look(self) -> bool:
        return 0 < self.rounds < fewest_rounds()

    @property
    def cost(self) -> tuple[float, float]:
        """A guess of the least and the most that is still to be spent."""
        prices = self.order.settings.model.prices
        return self.left * _cost(self.kind.low, prices), self.left * _cost(self.kind.high, prices)


@dataclass(frozen=True, slots=True)
class Step:
    """One finished try, as it is shown while the rest still runs."""

    done: int
    what: str
    seconds: float
    # Not told for designs.
    cost_usd: float | None
    outcome: Outcome
    spent_usd: float


def make_order(
    settings: Settings, setups: tuple[Setup, ...], task: AnyTask, *, made_up: bool
) -> runs.Order:
    model = settings.model
    if made_up:
        model = made_up_model(model.prices, model.thinking)
    return runs.Order(
        settings=replace(settings, model=model),
        setups=setups,
        task=task,
        claude_code=sandbox.CLAUDE_CODE_VERSION,
        stand_in=made_up,
        task_folder=task_folder(settings.task),
    )


def preview(order: runs.Order, found: runs.Run | None, only: SetupId | None = None) -> Preview:
    wanted = runs.choose(runs.make_plan(order), only)
    saved = {review.planned for review in runs.saved_reviews(found)} if found else set()
    done = len(saved.intersection(wanted))
    return Preview(order, found, _kind(order.task), only, done, len(wanted) - done)


def check_ready(task: AnyTask, times: int, only: SetupId | None = None) -> None:
    """Refuse a comparison that could give no answer."""
    if only:
        if isinstance(task, BriefSet):
            raise UserError("Designs are ranked against each other, so leave --no-skill-only out.")
        return
    not_ready = f"The task {task.id!r} is not ready to compare skills."
    if isinstance(task, Task) and len(task.bugs) != BUGS_TO_COMPARE:
        raise UserError(
            f"{not_ready} It holds {len(task.bugs)} bugs, so that you can measure how hard "
            f"each one is. A comparison needs {BUGS_TO_COMPARE}.",
            "Add --no-skill-only to measure them.",
        )
    if isinstance(task, TestedTask):
        _check_parts(task, times, not_ready)


def _check_parts(task: TestedTask, times: int, not_ready: str) -> None:
    size, part = len(task.problems), wording_of(task).part
    if not task.is_chosen:
        raise UserError(
            f"{not_ready} It holds {size} {part}s, and the model may get most of them right "
            "without help.",
            "Add --no-skill-only to see which ones it fails. The results page then shows "
            "how to choose those.",
        )
    if not can_be_clear(size, times):
        raise UserError(
            f"With {count(size, part)} and {count(times, 'repeat')}, even a skill that gets "
            "everything right would be too close to call.",
            f"Choose more {part}s, or raise `runs` in your settings file.",
        )


def check_answers(model: Model) -> None:
    """A model on this computer may not be started yet. Claude Code would try again for minutes."""
    if not model.is_local:
        return
    parts = urlsplit(model.address)
    host = "localhost" if parts.hostname == "host.docker.internal" else parts.hostname
    port = parts.port or (443 if parts.scheme == "https" else 80)
    try:
        socket.create_connection((host, port), ANSWER_SECONDS).close()
    except OSError:
        raise UserError(
            f"Nothing answers at {model.address}. Start the program that runs {model.name} first, "
            "and check the address."
        ) from None


@contextmanager
def connect(order: runs.Order, task: AnyTask, key: str | None) -> Iterator[tuple[Model, str]]:
    """The model to ask and its key. The free stand-in brings a key of its own."""
    model = order.settings.model
    if order.stand_in:
        with stand_in(task, model.prices) as (made_up, made_up_key):
            yield replace(made_up, thinking=model.thinking), made_up_key
        return
    if model.key_variable and not key:
        raise UserError(f"There is no API key for {model.name}.")
    yield model, key or NO_KEY


@contextmanager
def started(root: Path, order: runs.Order, found: runs.Run | None, key: str) -> Iterator[runs.Run]:
    """Get the sandbox and the run folder ready, and keep any other window out of that folder."""
    image = sandbox.ensure_image(browser=isinstance(order.task, BriefSet))
    run = found or runs.create_run(root, order, image, key)
    with runs.hold(run):
        yield runs.renew(run, order, image, key)


def carry_out(
    run: runs.Run,
    task: AnyTask,
    model: Model,
    key: str,
    only: SetupId | None = None,
    stop: Event | None = None,
) -> Iterator[Step]:
    """Do what is left, one try after another. Setting `stop` ends it with `Stopped`."""
    sandbox.remove_leftovers(run.id)
    wanted = runs.choose(run.plan, only)
    already = sum(saved.planned in wanted for saved in runs.saved_reviews(run))
    with TemporaryDirectory(prefix="openskillsbench-") as folder:
        run_review = partial(sandbox.run_review, stop=stop)
        work = runs.Work(hand_out(task, Path(folder)), model, key, run_review)
        for done, saved in enumerate(runs.carry_out(run, work, only), start=already + 1):
            what, cost = _what_was_done(run, task, saved, key)
            yield Step(done, what, saved.seconds, cost, saved.outcome, runs.spent(run))


def _what_was_done(
    run: runs.Run, task: AnyTask, saved: runs.SavedReview, key: str
) -> tuple[str, float | None]:
    name = saved.planned.problem
    if isinstance(task, BriefSet):
        # The setup and its cost stay out, so that they cannot sway the choices made later.
        shown = look_at(saved.folder, run.id, key).shown
        return f"{name}: {'page made' if shown else 'no page to show'}", None
    label = next(setup.label for setup in run.setups if setup.id == saved.planned.setup)
    if isinstance(task, TestedTask):
        label += f"  {name}: {judge_saved(task, saved, run.id, key).result}"
    return label, sum(call.cost_usd for call in runs.read_calls(saved.folder))


def _kind(task: AnyTask) -> Kind:
    if isinstance(task, ProblemSet):
        return PROBLEMS
    if isinstance(task, CaseSet):
        return FIXES
    if isinstance(task, BriefSet):
        return HEROES if all(is_hero(brief) for brief in task.briefs) else PAGES
    return REVIEWS


def _cost(usage: Usage, prices: Prices) -> float:
    return (
        usage.input * prices.input
        + usage.cache_write * prices.cache_write
        + usage.cache_read * prices.cache_read
        + usage.output * prices.output
    ) / 1_000_000
