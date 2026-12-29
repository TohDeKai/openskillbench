import json
import re
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import problem_files
import pytest
from test_report import ATTACK, text_of
from test_runs import KEY, Reviewer, carry_out, done, make_order, start

from openskillsbench import runs
from openskillsbench.model import Judgement, PlannedReview, ProblemSet, Result
from openskillsbench.problems import judge
from openskillsbench.report import write_results

Decide = Callable[[PlannedReview], bool]


@pytest.fixture(autouse=True)
def cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))


def finish(tmp_path: Path, task: ProblemSet, solves: Decide, runs_each: int = 5) -> runs.Run:
    """A finished run, with verdicts that need no container."""
    run = start(tmp_path, replace(make_order(tmp_path, runs_each), task=task))
    for saved in carry_out(run, Reviewer(has_skill=True)):
        save_verdict(saved, solves(saved.planned))
    return run


def save_verdict(saved: runs.SavedReview, solved: bool, detail: str = "") -> None:
    found = Judgement(Result.SOLVED if solved else Result.CRASHED, 1, 3, 0.5, detail)
    data = {"judge": judge.JUDGE, "result": found.result, "passed": 1, "tests": 3}
    data |= {"slowest": 0.5, "detail": detail}
    (saved.folder / "verdict.json").write_text(json.dumps(data))


def page_of(run: runs.Run, task: ProblemSet) -> str:
    return write_results(run, task, KEY).read_text()


def test_the_page_says_who_solved_more(tmp_path: Path) -> None:
    task = problem_files.small_set(tmp_path, "sum", "largest")
    page = page_of(finish(tmp_path, task, lambda planned: planned.setup == "a"), task)

    text = text_of(page)
    assert "careful solved more problems than quick or no skill" in text
    assert "10 solved against 0, of 10 tries each" in text
    assert re.findall(r"<h2[^>]*>(.*?)</h2>", page) == [
        "careful",
        "quick",
        "No skill",
        "Which problems were solved",
        "The numbers",
        "Every try",
        "How to read this",
    ]
    assert page.count("<details>") == 30
    assert page.count("Solved more") == 2
    assert "bug" not in text


def test_a_small_gap_is_too_close_to_call(tmp_path: Path) -> None:
    task = problem_files.small_set(tmp_path, "sum", "largest")
    run = finish(tmp_path, task, lambda planned: planned.setup == "a" and planned.run < 3)

    assert "careful, quick and no skill are too close to call" in text_of(page_of(run, task))


def test_measuring_shows_which_problems_leave_room_for_a_skill(tmp_path: Path) -> None:
    task = problem_files.small_set(tmp_path)
    run = finish(tmp_path, task, lambda planned: planned.problem == "sum" or planned.run == 1)

    text = text_of(page_of(run, task))

    assert "solved 1 of 2 problems every time it tried" in text
    assert "problems = [&quot;largest&quot;]" in text
    assert "That is few, so only a very large difference" in text
    assert "tick only these under “Problems” in the app, and set Repeats to 3." in text
    assert "A button there does both for you." in text
    assert "against" not in text.split("Which problems were solved")[0]
    assert "quick" not in text.split("Which problems were solved")[1].split("Every try")[0]


def test_a_page_can_be_made_before_any_try_is_finished(tmp_path: Path) -> None:
    measuring = problem_files.small_set(tmp_path)
    chosen = problem_files.small_set(tmp_path, "sum")
    for task in (measuring, chosen):
        run = start(tmp_path, replace(make_order(tmp_path), task=task))
        assert "0 of" in text_of(page_of(run, task))


def test_untrusted_text_cannot_become_part_of_the_page(tmp_path: Path) -> None:
    task = problem_files.small_set(tmp_path, "sum", "largest")
    hostile = replace(task.problems[0], title=ATTACK)
    task = replace(task, problems=(hostile, *task.problems[1:]))
    run = start(tmp_path, replace(make_order(tmp_path), task=task))
    for saved in carry_out(run, Reviewer(done(ATTACK))):
        save_verdict(saved, False, ATTACK)

    page = page_of(run, task)

    assert page.count("&lt;script&gt;") >= 10
    assert "<script" not in page
    assert "<img" not in page


def test_the_page_counts_the_tries_that_had_to_be_told_to_go_on(tmp_path: Path) -> None:
    task = problem_files.small_set(tmp_path, "sum", "largest")
    run = start(tmp_path, replace(make_order(tmp_path, 1), task=task))
    attempts = (done(told_to_go_on=planned.setup == "a") for planned in run.plan)
    for saved in carry_out(run, Reviewer(*attempts)):
        save_verdict(saved, True)

    text = text_of(page_of(run, task))

    assert "Tries where it had to be told to go on 2 of 2 up from 0 0 of 2 0 of 2" in text
    assert text.count("Told to go on") == 2


def test_made_up_numbers_promise_no_button_in_the_app(tmp_path: Path) -> None:
    task = problem_files.small_set(tmp_path)
    run = finish(tmp_path, task, lambda planned: False)

    text = text_of(page_of(replace(run, stand_in=True), task))

    assert "tick only these under “Problems” in the app" in text
    assert "A button there" not in text
