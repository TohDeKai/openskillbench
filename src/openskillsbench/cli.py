"""The commands: open the app, or compare, judge, rebuild results and download without it."""

from __future__ import annotations

import argparse
import os
import signal
import sys
import threading
import webbrowser
from collections.abc import Iterator, Sequence
from contextlib import suppress
from pathlib import Path

from openskillsbench import runs, sandbox, to_type
from openskillsbench.app.server import open_app
from openskillsbench.compare import (
    RUNS_FOLDER,
    Preview,
    carry_out,
    check_answers,
    check_ready,
    connect,
    make_order,
    preview,
    started,
)
from openskillsbench.designs import judging
from openskillsbench.designs.choices import judge_command, load_choices
from openskillsbench.designs.summary import fewest_rounds
from openskillsbench.model import (
    AnyTask,
    BriefSet,
    Model,
    Outcome,
    Settings,
    SetupId,
    UserError,
)
from openskillsbench.problems.source import download
from openskillsbench.report import write_results
from openskillsbench.results import duration, make_setups, money
from openskillsbench.settings import load_settings
from openskillsbench.skills import check_skill
from openskillsbench.tasks import load_task, source_of, task_folder

STOPPED_BY_USER = 130


def main(arguments: Sequence[str] | None = None) -> int:
    given = list(sys.argv[1:] if arguments is None else arguments)
    options = _parser().parse_args(given)
    try:
        if options.command == "app":
            return _app(options.no_open)
        if options.command == "report":
            return _report(options.run_folder)
        if options.command == "judge":
            return _judge(options.run_folder, options.no_open)
        if options.command == "download":
            return _download(options.task)
        return _compare(options, to_type(*given))
    except UserError as error:
        print(error, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nStopped. Nothing was started.", file=sys.stderr)
        return STOPPED_BY_USER


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="openskillsbench", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    app = commands.add_parser(
        "app",
        help="do all of this in your browser",
        description="Opens the app on this computer. Results go in the folder `runs` where you "
        "start this. Keep the terminal open while a comparison runs.",
    )
    app.add_argument("--no-open", action="store_true", help="only print the address")
    compare = commands.add_parser(
        "compare",
        help="compare two skills and no skill on one task",
        description="Results go in the folder `runs` where you start this. "
        "Start it again there to go on with a comparison that was stopped.",
    )
    compare.add_argument("settings", type=Path, help="the settings file, such as deepseek.toml")
    compare.add_argument(
        "--stand-in", action="store_true", help="use a free made-up model: no key, nothing spent"
    )
    compare.add_argument(
        "--no-skill-only",
        action="store_const",
        const="none",
        help="do only the part without a skill, to see cheaply how hard the task is; "
        "start again without this to do the rest",
    )
    compare.add_argument("--yes", action="store_true", help="start without asking")
    compare.add_argument("--no-open", action="store_true", help="do not open the results page")
    report = commands.add_parser(
        "report", help="score what is saved again and rebuild the results page, free"
    )
    report.add_argument("run_folder", type=Path, help="a folder inside `runs`")
    judge = commands.add_parser(
        "judge",
        help="choose between designs without knowing who made them, free",
        description="Opens a page on this computer. Close it at any time: what you chose is "
        "saved, and the same command goes on from there.",
    )
    judge.add_argument("run_folder", type=Path, help="a folder inside `runs`")
    judge.add_argument("--no-open", action="store_true", help="only print the address")
    download = commands.add_parser("download", help="get the problems that a task needs, free")
    download.add_argument("task", help="the task, such as hard-problems")
    return parser


def _app(stay_closed: bool) -> int:
    closing = threading.Event()
    # Ctrl-C, a closed terminal window, and the system. Each one stops a comparison cleanly.
    for ending in (signal.SIGINT, signal.SIGHUP, signal.SIGTERM):
        signal.signal(ending, lambda *_: closing.set())
    with open_app(RUNS_FOLDER, Path.home(), webbrowser.open) as address:
        print(
            f"The app is open here: {address}\n"
            "Keep this window open. To close the app, press Ctrl-C.",
            flush=True,
        )
        if not stay_closed:
            webbrowser.open(address)
        closing.wait()
        # A second Ctrl-C ends it at once.
        signal.signal(signal.SIGINT, signal.default_int_handler)
        # The window may be gone already.
        with suppress(OSError):
            print("\nClosing. What is finished is saved.", flush=True)
    return 0


def _report(folder: Path) -> int:
    run = runs.load_run(folder)
    task = load_task(run.settings.task, run.settings.problems)
    print(f"Results: {write_results(run, task)}")
    return 0


def _judge(folder: Path, stay_closed: bool) -> int:
    run = runs.load_run(folder)
    task = load_task(run.settings.task, run.settings.problems)
    if not isinstance(task, BriefSet):
        raise UserError("This run has no designs to choose between. Its results are ready.")
    if run.task_fingerprint != task.fingerprint:
        raise UserError(f"The briefs have changed since the run in {folder}, so go no further.")

    def show(address: str) -> None:
        print(
            f"Choose here: {address}\nTo stop, press Ctrl-C. What you chose is saved.", flush=True
        )
        if not stay_closed:
            webbrowser.open(address)

    sandbox.check_docker()
    with runs.hold(run):
        if load_choices(run).is_revealed:
            print("You have chosen in every round already.")
        else:
            print("Preparing the pages.", flush=True)
            try:
                judging.serve(run, task, show)
            except KeyboardInterrupt:
                print(f"\nStopped. To go on:\n  {judge_command(run)}", file=sys.stderr)
                return STOPPED_BY_USER
        page = write_results(run, task)
    print(f"Results: {page}")
    if not stay_closed:
        webbrowser.open(page.resolve().as_uri())
    return 0


def _download(task_id: str) -> int:
    source = source_of(task_folder(task_id))
    if source is None:
        raise UserError(f"The task {task_id!r} needs no download.")
    print(f"Getting {source.megabytes} from {source.address}")
    print(f"Saved as {download(source)}")
    return 0


def _compare(options: argparse.Namespace, command: str) -> int:
    settings, only = load_settings(options.settings), options.no_skill_only
    skills = (check_skill(settings.skills[0]), check_skill(settings.skills[1]))
    task = load_task(settings.task, settings.problems)
    check_ready(task, settings.runs, only)
    sandbox.check_docker()
    own_key = None if options.stand_in else _key_of(settings)
    if not options.stand_in:
        check_answers(settings.model)
    order = make_order(settings, make_setups(skills), task, made_up=options.stand_in)
    found = runs.find_unfinished(RUNS_FOLDER, order)
    print(_what_will_run(preview(order, found, only)))
    if not (options.yes or _agreed()):
        print("Nothing was started.")
        return 0
    print("Preparing the sandbox. The first time takes a few minutes.")
    with connect(order, task, own_key) as (model, key):
        with started(RUNS_FOLDER, order, found, key) as run:
            try:
                _do_reviews(run, task, model, key, only)
            except KeyboardInterrupt:
                message = f"\nStopped. What is finished is saved. To go on:\n  {command}"
                print(message, file=sys.stderr)
                sandbox.remove_leftovers(run.id)
                return STOPPED_BY_USER
            page = write_results(run, task, key)
    if isinstance(task, BriefSet) and not load_choices(run).is_revealed:
        print("\nAll pages are made. Now choose between them, without knowing who made which:")
        print(f"  {judge_command(run)}")
        return 0
    print(f"\nResults: {page}")
    if not options.no_open:
        webbrowser.open(page.resolve().as_uri())
    return 0


def _key_of(settings: Settings) -> str | None:
    if not settings.model.key_variable:
        return None
    key = os.environ.get(settings.model.key_variable, "").strip()
    if not key:
        raise UserError(
            f"The environment variable {settings.model.key_variable} is not set. "
            "Put your API key in it, or add --stand-in to try this for free."
        )
    return key


def _do_reviews(run: runs.Run, task: AnyTask, model: Model, key: str, only: SetupId | None) -> None:
    size = len(runs.choose(run.plan, only))
    made_up = " (made up)" if run.stand_in else ""
    for step in carry_out(run, task, model, key, only):
        cost = "" if step.cost_usd is None else f"  {money(step.cost_usd)}"
        ended = "" if step.outcome is Outcome.FINISHED else f"  (stopped: {step.outcome})"
        print(
            f"{step.done:>2} of {size}  {step.what}  {duration(step.seconds)}{cost}  "
            f"total {money(step.spent_usd)}{made_up}{ended}",
            flush=True,
        )


def _agreed() -> bool:
    if not sys.stdin.isatty():
        raise UserError("There is no terminal to ask in. Add --yes to start without asking.")
    try:
        return input("Start? [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def _what_will_run(plan: Preview) -> str:
    order, found, kind = plan.order, plan.found, plan.kind
    settings, limits = order.settings, order.settings.limits
    each = "only those without a skill" if plan.only else f"{settings.runs} {kind.each}"
    where = "" if order.stand_in else f" at {settings.model.address}"
    thinking = f", {it} thinking" if (it := settings.model.thinking) else ""
    spent = f", {money(runs.spent(found))} used so far" if found else ""
    dollars = f"{money(limits.total_usd)} in total{spent}; {money(limits.review_usd)} and "
    if settings.model.is_free:
        dollars = ""
    lines = [
        f"Task      {order.task.title}",
        f"Setups    {', '.join(setup.label for setup in order.setups)}",
        f"Model     {settings.model.name}{where}{thinking}",
        f"{kind.tries:<9} {plan.left} to do, {plan.done} already done, {each}",
        *_rounds(plan),
        *_what_it_costs(plan),
        f"Limits    {dollars}{limits.review_minutes:g} minutes for each one",
    ]
    if found:
        lines.append(f"Going on with {found.folder}")
    return "\n".join(lines)


def _rounds(plan: Preview) -> Iterator[str]:
    if plan.rounds:
        yield f"Rounds    {plan.rounds} for you to judge, each with three pages for one brief"
    if plan.is_first_look:
        yield f"          That is a first look. A clear answer takes at least {fewest_rounds()}."


def _what_it_costs(plan: Preview) -> Iterator[str]:
    if plan.order.stand_in:
        yield "Cost      Nothing is spent: this uses a stand-in model, not a real one."
        yield "          All results and costs it shows are made up."
        return
    if plan.order.settings.model.is_free:
        yield "Cost      Nothing is spent: the model has no price."
        return
    low, high = plan.cost
    yield f"Cost      {money(low)} to {money(high)} for what is to do. This is a guess."
