"""The lanes of a comparison before it has results: what is planned, and how far each one is."""

import re
from dataclasses import replace
from pathlib import Path

import pytest
from design_files import small_set
from test_runs import Reviewer, carry_out, make_order, make_work, start

from openskillsbench import compare, runs
from openskillsbench.app.lanes import MOST_CELLS, Lane, lanes_html, lanes_of


def shown(lanes: tuple[Lane, ...]) -> list[tuple[str, int, int]]:
    return [(lane.name, lane.done, lane.size) for lane in lanes]


def words(lanes: tuple[Lane, ...]) -> str:
    return " ".join(re.sub(r"<[^>]+>", " ", lanes_html(lanes)).split())


def make_designs(tmp_path: Path) -> runs.Order:
    order = make_order(tmp_path, 1)
    return replace(order, settings=replace(order.settings, task="heroes"), task=small_set())


def test_a_plan_shows_the_skills_first_and_a_cell_for_each_try(tmp_path: Path) -> None:
    lanes = lanes_of(compare.preview(make_order(tmp_path), None), None)

    assert shown(lanes) == [("careful", 0, 2), ("quick", 0, 2), ("No skill", 0, 2)]
    assert words(lanes) == "careful 2 to do quick 2 to do No skill 2 to do"
    assert lanes_html(lanes).count("<i></i>") == 6


def test_the_lanes_fill_up_and_mark_the_try_that_runs(tmp_path: Path) -> None:
    order = make_order(tmp_path)
    run = start(tmp_path, order)
    next(runs.carry_out(run, make_work(run, Reviewer())))
    names = {setup.id: setup.label for setup in order.setups}
    first, second = (names[planned.setup] for planned in run.plan[:2])

    lanes = lanes_of(compare.preview(order, run), run, has_started=True, is_running=True)

    assert {lane.name: lane.done for lane in lanes if lane.done} == {first: 1}
    assert [lane.name for lane in lanes if lane.is_busy] == [second]
    page = lanes_html(lanes)
    assert (page.count('class="done"'), page.count('class="busy"')) == (1, 1)
    assert words(lanes).count("0 of 2 done") == 2


def test_nothing_is_marked_as_running_when_it_has_stopped_or_is_finished(tmp_path: Path) -> None:
    order = make_order(tmp_path)
    run = start(tmp_path, order)
    plan = compare.preview(order, run)
    assert not any(lane.is_busy for lane in lanes_of(plan, run, has_started=True))

    carry_out(run, Reviewer())
    lanes = lanes_of(plan, run, has_started=True, is_running=True)
    assert shown(lanes) == [("careful", 2, 2), ("quick", 2, 2), ("No skill", 2, 2)]
    assert not any(lane.is_busy for lane in lanes)


def test_designs_that_are_being_made_never_show_which_setup_is_how_far(tmp_path: Path) -> None:
    order = make_designs(tmp_path)
    plan = compare.preview(order, None)
    assert len(lanes_of(plan, None)) == 3
    assert shown(lanes_of(plan, None, has_started=True)) == [("All pages", 0, 6)]

    run = start(tmp_path, order)
    next(runs.carry_out(run, make_work(run, Reviewer())))
    for has_started in (True, False):
        lanes = lanes_of(plan, run, has_started=has_started, is_running=has_started)
        assert shown(lanes) == [("All pages", 1, 6)]
        assert not re.search("careful|quick|skill", lanes_html(lanes))


def test_a_first_round_without_skills_has_one_lane(tmp_path: Path) -> None:
    plan = replace(compare.preview(make_order(tmp_path), None), only="none")
    assert shown(lanes_of(plan, None)) == [("No skill", 0, 2)]


def test_a_damaged_review_does_not_break_the_page(tmp_path: Path) -> None:
    order = make_order(tmp_path)
    run = start(tmp_path, order)
    saved = next(runs.carry_out(run, make_work(run, Reviewer())))
    (saved.folder.parent / "review.json").write_text("{")

    lanes = lanes_of(compare.preview(order, None), run, has_started=True)
    assert sum(lane.done for lane in lanes) == 1


@pytest.mark.parametrize(("size", "has_cells"), [(MOST_CELLS, True), (MOST_CELLS + 1, False)])
def test_very_many_tries_are_one_bar(size: int, has_cells: bool) -> None:
    page = lanes_html((Lane("careful", size, done=3),))

    assert ("<i" in page) is has_cells
    assert (f'<progress max="{size}" value="3"' in page) is not has_cells
    assert f"3 of {size} done" in page


def test_the_name_of_a_skill_cannot_become_part_of_the_page() -> None:
    assert "<b>" not in lanes_html((Lane("<b>bold</b>", 1),))
