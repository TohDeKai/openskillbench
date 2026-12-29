"""The results page of a comparison on bugs."""

import json
import re
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest
from bug_files import ADDS, make_task
from test_report import ATTACK, text_of
from test_runs import KEY, Reviewer, carry_out, make_order, start

from openskillsbench import runs
from openskillsbench.fixes import changes, judge, page, read_cases
from openskillsbench.model import Case, CaseSet, PlannedReview
from openskillsbench.report import write_results

FAILED = "Two numbers are added.\nThe project’s own tests still pass."
Change = Callable[[PlannedReview], changes.Changes]


def fix(planned: PlannedReview) -> changes.Changes:
    return {"shop/sums.py": ADDS}


def bugs(tmp_path: Path, *chosen: str) -> CaseSet:
    folder = tmp_path / "shop-bugs"
    return read_cases(make_task(folder, "wrong-sum", "wrong-tax"), chosen)


def finish(
    tmp_path: Path,
    task: CaseSet,
    fixes: Callable[[PlannedReview], bool],
    change: Change = fix,
    runs_each: int = 5,
) -> str:
    """The page of a finished run, with verdicts that need no container."""
    run = start(tmp_path, replace(make_order(tmp_path, runs_each), task=task))
    cases = {case.id: case for case in task.problems}
    for saved in carry_out(run, Reviewer(has_skill=True)):
        save(saved, cases[saved.planned.problem], fixes(saved.planned), change(saved.planned))
    return write_results(run, task, KEY).read_text()


def save(saved: runs.SavedReview, case: Case, is_fixed: bool, changed: changes.Changes) -> None:
    result = "fixed" if is_fixed else "not fixed"
    verdict = {"result": result, "passed": 3 if is_fixed else 1, "tests": 3, "slowest": 0.5}
    verdict |= {"judge": judge.judge_mark(case), "detail": "" if is_fixed else FAILED}
    if text := changes.to_text(changed):
        (saved.folder / "changes.json").write_text(text)
        (saved.folder / "verdict.json").write_text(json.dumps(verdict))


def test_the_page_says_who_fixed_more_and_what_was_wrong(tmp_path: Path) -> None:
    task = bugs(tmp_path, "wrong-sum", "wrong-tax")

    made = finish(tmp_path, task, lambda planned: planned.setup == "a")

    text = text_of(made)
    assert "careful fixed more bugs than quick or no skill" in text
    assert "10 fixed against 0, of 10 tries each" in text
    assert "The sum is wrong wrong-sum Logic 5 of 5 0 of 5 0 of 5" in text
    assert "It took one from the other." in text
    assert re.findall(r"<h2[^>]*>(.*?)</h2>", made) == [
        "careful",
        "quick",
        "No skill",
        "Which bugs were fixed",
        "What was wrong",
        "The numbers",
        "Every try",
        "How to read this",
    ]
    assert "problem" not in text
    assert "solved" not in text


def test_every_try_shows_its_failed_checks_and_its_change(tmp_path: Path) -> None:
    made = finish(tmp_path, bugs(tmp_path, "wrong-sum"), lambda planned: planned.setup == "a")

    text = text_of(made)
    assert text.count("It passed all 3 checks.") == 5
    assert text.count("It failed 2 of 3 checks.") == 10
    assert made.count("<li>Two numbers are added.</li>") == 10
    assert made.count("<b>shop/sums.py</b>") == 15
    assert made.count("<del>-    return a - b</del><ins>+    return a + b</ins>") == 15


def test_a_try_without_a_change_says_so(tmp_path: Path) -> None:
    made = finish(tmp_path, bugs(tmp_path, "wrong-sum"), lambda planned: False, lambda planned: {})

    text = text_of(made)
    assert text.count("It changed nothing in the project.") == 15
    assert "What it changed" not in text


def test_measuring_shows_which_bugs_leave_room_for_a_skill(tmp_path: Path) -> None:
    made = finish(tmp_path, bugs(tmp_path), lambda planned: planned.problem == "wrong-tax")

    text = text_of(made)
    assert "Without a skill, the model fixed 1 of 2 bugs every time it tried." in text
    assert "The other 1 leaves room for a skill to help. That is few" in text
    assert "tick only these under “Bugs” in the app, and set Repeats to 5." in text
    assert "problems = [&quot;wrong-sum&quot;]" in text


def test_what_an_agent_wrote_cannot_become_part_of_the_page(tmp_path: Path) -> None:
    changed: changes.Changes = {"shop/sums.py": ATTACK, f"{ATTACK.replace('/', '')}.py": ATTACK}

    made = finish(
        tmp_path, bugs(tmp_path, "wrong-sum"), lambda planned: False, lambda planned: changed
    )

    assert made.count("&lt;script&gt;") >= 15
    assert "<script" not in made
    assert "<img" not in made


def test_a_very_long_change_is_cut_and_says_where_all_of_it_is(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(page, "MAX_LINES", 10)
    changed: changes.Changes = {"new.py": "".join(f"line {n}\n" for n in range(20))}

    made = finish(
        tmp_path, bugs(tmp_path, "wrong-sum"), lambda planned: False, lambda planned: changed
    )

    assert "+line 7</ins>" in made
    assert "line 8" not in made
    assert text_of(made).count("Only the first 10 lines are shown here.") == 15
    assert "changes.json under reviews/001-wrong-sum-" in text_of(made)
