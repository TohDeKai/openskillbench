"""A finished design run with made-up pages and looks, so that tests need no container."""

import json
from collections.abc import Callable
from dataclasses import asdict, replace
from pathlib import Path

from test_runs import Reviewer, carry_out, done, make_order, start

from openskillsbench import runs
from openskillsbench.designs import looks
from openskillsbench.model import Brief, BriefSet, Look, PlannedReview, SetupId

# The smallest thing that looks like the pictures: they are only passed on here.
PICTURE = b"RIFF\x00\x00\x00\x00WEBP"
FINE = Look(shown=True)
LookOf = Callable[[PlannedReview], Look]


def small_set(count: int = 2) -> BriefSet:
    briefs = tuple(
        Brief(f"brief-{n}", "component", f"Thing {n}", f"**What:** thing <{n}>\n\n- one\n- two")
        for n in range(1, count + 1)
    )
    return BriefSet("small", "Small pages", briefs, "briefs-1")


def finish(
    tmp_path: Path,
    task: BriefSet,
    runs_each: int = 1,
    look_of: LookOf = lambda planned: FINE,
    told_to_go_on: SetupId | None = None,
) -> runs.Run:
    order = make_order(tmp_path, runs_each)
    run = start(
        tmp_path, replace(order, settings=replace(order.settings, task="heroes"), task=task)
    )
    return make_pages(run, look_of, told_to_go_on)


def make_pages(
    run: runs.Run, look_of: LookOf = lambda planned: FINE, told_to_go_on: SetupId | None = None
) -> runs.Run:
    """Every page of the run, made up, with what the checks found on it."""
    attempts = (done(told_to_go_on=planned.setup == told_to_go_on) for planned in run.plan)
    for saved in carry_out(run, Reviewer(*attempts, has_skill=True)):
        page = f"<!DOCTYPE html><html lang=en><title>{saved.planned.id}</title><h1>Hi</h1>"
        (saved.folder / "index.txt").write_text(page)
        look = {"looker": looks.LOOKER, **asdict(look_of(saved.planned))}
        (saved.folder / "look.json").write_text(json.dumps(look))
        for name in looks.PICTURES:
            (saved.folder / f"{name}.webp").write_bytes(PICTURE)
    return run
