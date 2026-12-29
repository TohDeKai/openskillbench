from dataclasses import replace
from pathlib import Path

import pytest
from design_files import FINE, finish, small_set
from test_runs import Reviewer, make_order, make_work, start

from openskillsbench import runs
from openskillsbench.designs.choices import (
    Choices,
    decided,
    load_choices,
    make_rounds,
    rank,
    save_choices,
)
from openskillsbench.model import Look, UserError


def test_every_brief_and_run_is_a_round_with_all_setups_in_an_order_that_varies(
    tmp_path: Path,
) -> None:
    run = finish(tmp_path, small_set(4), runs_each=3)

    rounds = make_rounds(run, small_set(4))

    assert len({it.id for it in rounds}) == 12
    assert [it.id for it in rounds] != sorted(it.id for it in rounds)
    orders = [tuple(entry.setup for entry in it.entries) for it in rounds]
    assert all(sorted(order) == ["a", "b", "none"] for order in orders)
    assert len(set(orders)) > 2
    # Stopping and going on must not move the pages around.
    assert make_rounds(runs.load_run(run.folder), small_set(4)) == rounds


def test_pages_that_are_not_made_yet_cannot_be_judged(tmp_path: Path) -> None:
    run = start(tmp_path, replace(make_order(tmp_path, 1), task=small_set()))
    next(runs.carry_out(run, make_work(run, Reviewer())))

    with pytest.raises(UserError, match="5 of 6 pages are not made yet"):
        make_rounds(run, small_set())


def test_places_have_no_holes_and_a_missing_page_comes_last(tmp_path: Path) -> None:
    task = small_set(1)
    all_there = make_rounds(finish(tmp_path / "x", task), task)[0].entries
    one_missing = make_rounds(
        finish(tmp_path / "y", task, look_of=lambda it: Look(it.setup != "a")), task
    )[0].entries

    assert rank(all_there, {"none": 3, "a": 1, "b": 3}) == {"none": 2, "a": 1, "b": 2}
    assert rank(one_missing, {"none": 1, "b": 1}) == {"none": 1, "b": 1, "a": 2}


def test_a_round_with_one_page_decides_itself(tmp_path: Path) -> None:
    task = small_set(1)
    run = finish(tmp_path, task, look_of=lambda it: FINE if it.setup == "b" else Look(False))
    rounds = make_rounds(run, task)

    assert not rounds[0].needs_a_choice
    assert decided(rounds, Choices({})) == {"brief-1-1": {"b": 1, "none": 2, "a": 2}}


def test_choices_are_saved_and_a_damaged_file_is_a_plain_message(tmp_path: Path) -> None:
    run = finish(tmp_path, small_set())
    assert load_choices(run) == Choices({})
    choices = Choices({"brief-1-1": {"none": 1, "a": 2, "b": 2}}, is_revealed=True)

    save_choices(run, choices)

    assert load_choices(run) == choices
    for damaged in ("{", '{"schema": 1, "revealed": true, "rounds": {"x": {"a": 1}}}', "[]"):
        (run.folder / "choices.json").write_text(damaged)
        with pytest.raises(UserError, match="is damaged"):
            load_choices(run)
