import json
import re
from dataclasses import replace
from pathlib import Path

import pytest
from design_files import FINE, finish, small_set
from test_report import text_of
from test_runs import KEY, Reviewer, make_order, make_work, start

from openskillsbench import runs
from openskillsbench.designs import live
from openskillsbench.designs.choices import Choices, make_rounds, save_choices
from openskillsbench.designs.summary import fewest_rounds
from openskillsbench.model import BriefSet, Look, PlannedReview, UserError
from openskillsbench.report import write_results


@pytest.fixture(autouse=True)
def fonts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(live, "copy_fonts", lambda to: None)


def reveal(run: runs.Run, task: BriefSet, places: dict[str, int]) -> str:
    chosen = {it.id: places for it in make_rounds(run, task)}
    save_choices(run, Choices(chosen, is_revealed=True))  # type: ignore[arg-type]
    return write_results(run, task, KEY).read_text()


def test_before_the_choice_the_page_gives_nothing_away(tmp_path: Path) -> None:
    task = small_set()
    run = finish(tmp_path, task, look_of=lambda it: Look(True, faint=9 if it.setup == "a" else 0))

    page = write_results(run, task, KEY).read_text()

    text = text_of(page)
    assert "Your choice comes first" in text
    assert f"uv run openskillsbench judge {run.folder}" in text
    assert re.findall(r"<h[12][^>]*>(.*?)</h[12]>", page) == ["Your choice comes first"]
    assert "careful" not in text.split("Spent")[0]
    assert "<img" not in page and "per page" not in text.lower()
    assert json.loads((run.folder / "results.json").read_text())["chosen"] is False


def test_an_unfinished_run_says_how_to_go_on(tmp_path: Path) -> None:
    task = small_set()
    run = start(tmp_path, replace(make_order(tmp_path, 1), task=task))
    saved = next(runs.carry_out(run, make_work(run, Reviewer())))
    (saved.folder / "index.txt").unlink(missing_ok=True)

    text = text_of(write_results(run, task, KEY).read_text())

    assert "1 of 6 pages are made" in text


def test_a_setup_that_always_wins_ranks_higher(tmp_path: Path) -> None:
    task = small_set(4)
    run = finish(tmp_path, task, runs_each=2)

    page = reveal(run, task, {"none": 3, "a": 1, "b": 2})

    text = text_of(page)
    assert "careful ranked higher than quick or no skill" in text
    assert "quick ranked higher than no skill" in text
    assert "Better in 8 rounds, worse in 0" in text
    assert re.findall(r"<h2[^>]*>(.*?)</h2>", page) == [
        "careful",
        "quick",
        "No skill",
        "Who made what",
        "The numbers",
        "Every page",
        "How to read this",
    ]
    assert page.count("<figure>") == 24
    link = re.findall(r'<figure><a href="([^"]+)"', page)[0]
    assert (run.folder / link).exists()
    assert page.count("Ranked higher") == 3


def test_equal_places_are_too_close_to_call(tmp_path: Path) -> None:
    task = small_set(4)
    run = finish(tmp_path, task, runs_each=2)

    text = text_of(reveal(run, task, {"none": 1, "a": 1, "b": 1}))

    assert "careful, quick and no skill are too close to call on design" in text
    assert "Better in 0 rounds, worse in 0, 8 equal" in text


def test_a_small_start_says_that_it_cannot_be_clear(tmp_path: Path) -> None:
    task = small_set(3)
    text = text_of(reveal(finish(tmp_path, task), task, {"none": 3, "a": 1, "b": 2}))

    assert fewest_rounds() == 7
    assert "3 rounds cannot give a clear answer, whoever wins. It takes at least 7" in text
    assert "too close to call" in text


def test_the_checks_are_counted_and_kept_out_of_the_answer(tmp_path: Path) -> None:
    def look_of(planned: PlannedReview) -> Look:
        if planned.setup == "none" and planned.problem == "brief-1":
            return Look(False)
        return Look(True, True, 3, 1, 2) if planned.setup == "a" else FINE

    task = small_set(2)
    run = finish(tmp_path, task, look_of=look_of)

    page = reveal(run, task, {"none": 2, "a": 1, "b": 1})

    text = text_of(page)
    assert "Fault: sideways scrolling on a phone 2 of 2 up from 0 0 of 2 0 of 2" in text
    assert (
        "Fault: a page that could not be shown 0 of 2 100% fewer 0 of 2 100% fewer 1 of 2" in text
    )
    assert "3 pieces of text have too little contrast" in text
    assert "No page to show" in text
    data = json.loads((run.folder / "results.json").read_text())
    assert [setup["pages_with_faint_text"] for setup in data["setups"]] == [0, 2, 0]
    assert [setup["rounds_first"] for setup in data["setups"]] == [0, 2, 2]
    assert data["rounds"]["brief-1-1"] == {"none": 2, "a": 1, "b": 1}


def test_faults_that_no_page_has_take_one_line_and_not_a_table(tmp_path: Path) -> None:
    task = small_set(2)
    run = finish(tmp_path, task, look_of=lambda it: Look(True, faint=2 if it.setup == "a" else 0))

    text = text_of(reveal(run, task, {"none": 1, "a": 1, "b": 1}))

    assert text.count("Fault: ") == 1
    assert "Fault: text that is hard to read 2 of 2 up from 0 0 of 2 0 of 2" in text
    assert "Not found: sideways scrolling on a phone, a script that fails" in text


def test_a_changed_task_is_not_scored(tmp_path: Path) -> None:
    task = small_set()
    run = finish(tmp_path, task)

    with pytest.raises(UserError, match="has changed since"):
        write_results(run, replace(task, fingerprint="other"), KEY)


def test_who_had_to_be_told_to_go_on_is_shown_only_after_the_choice(tmp_path: Path) -> None:
    task = small_set(2)
    run = finish(tmp_path, task, told_to_go_on="b")

    before = text_of(write_results(run, task, KEY).read_text())
    after = text_of(reveal(run, task, {"none": 1, "a": 1, "b": 1}))

    assert "told to go on" not in before.lower()
    assert "Pages where it had to be told to go on 0 of 2 2 of 2 up from 0 0 of 2" in after
    assert after.count("Told to go on") == 2
