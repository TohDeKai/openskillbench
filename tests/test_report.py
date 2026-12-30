import json
import re
from dataclasses import replace
from pathlib import Path

import pytest
from test_runs import (
    KEY,
    Reviewer,
    carry_out,
    done,
    finding,
    forget_the_reply,
    make_order,
    make_task,
    make_work,
    start,
)

from openskillsbench import runs
from openskillsbench.model import Attempt, UserError
from openskillsbench.page import headline
from openskillsbench.report import write_results

ATTACK = '</td><script>alert(1)</script><img src=x onerror="alert(2)">'


def review_with(*findings: dict[str, object]) -> Attempt:
    return done(json.dumps(findings))


def finish(tmp_path: Path, by_setup: dict[str, Attempt], stand_in: bool = False) -> runs.Run:
    order = replace(make_order(tmp_path), stand_in=stand_in)
    run = start(tmp_path, order)
    carry_out(run, Reviewer(*(by_setup.get(p.setup, done()) for p in run.plan)))
    return run


def page_of(run: runs.Run, tmp_path: Path) -> str:
    return write_results(run, make_task(tmp_path), KEY).read_text()


def text_of(page: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", page.split("</style>")[1]))


def test_the_page_gives_the_answer_then_the_evidence_in_order(tmp_path: Path) -> None:
    good = review_with(finding(1), finding(2), finding(3), {**finding(1), "file": "safe.py"})
    page = page_of(finish(tmp_path, {"a": good}), tmp_path)

    assert "careful found more bugs than quick or no skill" in page
    assert "Bug number 1" in page
    headings = re.findall(r"<h2[^>]*>(.*?)</h2>", page)
    assert headings == [
        "careful",
        "quick",
        "No skill",
        "Which bugs were found",
        "The numbers",
        "Findings to check by hand",
        "Every review",
        "How to read this",
    ]
    assert page.count("<details>") == 6
    assert page.count("More bugs") == 2
    assert page.count("Too close to call") == 1
    assert "2 of 2" in text_of(page)


def test_the_answer_shows_each_setup_with_its_cost_and_the_no_skill_result(tmp_path: Path) -> None:
    good = review_with(finding(1), finding(2), finding(3))
    text = text_of(page_of(finish(tmp_path, {"a": good}), tmp_path))

    answer = text.split("Which bugs were found")[0]
    assert "careful 3.0 of 6 bugs found" in answer
    assert "No skill 0.0 of 6 bugs found" in answer
    assert "$0.10 per review" in answer
    assert "More bugs Against no skill: 3.0 bugs against 0.0" in answer
    assert "careful against quick 3.0 bugs against 0.0 More bugs" in answer


def test_all_lanes_share_one_scale_with_a_line_at_no_skill(tmp_path: Path) -> None:
    by_setup = {
        "none": review_with(finding(1)),
        "a": review_with(finding(1), finding(2), finding(3)),
    }
    page = page_of(finish(tmp_path, by_setup), tmp_path)

    scales = re.findall(r'<div class="scale"[^>]*>(.*?)</div>', page)
    columns = [re.findall(r"<span>((?:<i></i>)*)<b>(\d)</b></span>", scale) for scale in scales]
    # Seven equal columns in every lane, so a block further to the right always means more bugs.
    assert [[number for _, number in lane] for lane in columns] == [list("0123456")] * 3
    found = [[int(number) for blocks, number in lane if blocks] for lane in columns]
    assert found == [[3], [0], [1]]
    # The line through all lanes goes through the middle of the column where no skill stands.
    assert f'class="lanes" style="--none:{1.5 / 7:.2%}"' in page


def test_a_setup_without_reviews_shows_no_count(tmp_path: Path) -> None:
    run = start(tmp_path, make_order(tmp_path))

    text = text_of(page_of(run, tmp_path))

    assert "0 of 0" not in text.split("How to read this")[0]


def test_untrusted_text_cannot_become_part_of_the_page(tmp_path: Path) -> None:
    hostile = review_with(
        finding(1, ATTACK), {"file": ATTACK, "line": 3, "problem": f"{ATTACK}\ud800"}
    )
    page = page_of(finish(tmp_path, {"a": hostile}), tmp_path)

    assert page.count("&lt;script&gt;") >= 4
    assert "<script" not in page
    assert "<img" not in page


def test_the_page_needs_nothing_from_outside(tmp_path: Path) -> None:
    page = page_of(finish(tmp_path, {}), tmp_path)

    assert "default-src 'none'; style-src 'unsafe-inline'" in page
    assert page.count('<link rel="icon" href="data:image/svg+xml;base64,') == 1
    rest = re.sub(r'<link rel="icon" href="data:[^"]+">', "", page)
    assert not re.search(r"<(script|link|img|iframe)|@import|\b(src|href)=", rest)
    assert set(re.findall(r"url\(([^,]+),", page)) == {"data:font/woff2;base64"}
    assert "font-src data:" in page


def test_light_and_dark_can_be_chosen_without_a_script(tmp_path: Path) -> None:
    page = page_of(finish(tmp_path, {}), tmp_path)

    assert re.findall(r'name="look" id="([^"]+)"', page) == ["look-light", "look-dark", "look-auto"]
    assert re.findall(r'name="look" id="([^"]+)"[^>]* checked>', page) == ["look-auto"]
    for look in ("light", "dark"):
        assert f":has(#look-{look}:checked)){{color-scheme:{look}}}" in page


def test_the_name_of_a_skill_is_never_split_in_the_headline() -> None:
    shown = headline("On this task, careful-review found more bugs than <no-skill>.")

    assert shown == (
        '<h1>On this task, <span class="whole">careful-review</span> found more bugs than '
        '<span class="whole">&lt;no-skill&gt;.</span></h1>'
    )


@pytest.mark.parametrize("stand_in", [True, False])
def test_only_a_stand_in_run_says_its_numbers_are_made_up(tmp_path: Path, stand_in: bool) -> None:
    page = page_of(finish(tmp_path, {}, stand_in), tmp_path)

    assert ("made up" in page.split("<h1>")[0]) is stand_in


def test_a_task_that_is_still_being_measured_gives_no_answer_about_skills(tmp_path: Path) -> None:
    task = make_task(tmp_path)
    measured = replace(task, bugs=task.bugs[:-1])

    text = text_of(write_results(finish(tmp_path, {}), measured, KEY).read_text())

    assert f"This task still holds {len(measured.bugs)} bugs" in text
    assert "against" not in text.split("Which bugs were found")[0]


def test_an_unfinished_run_draws_no_conclusion(tmp_path: Path) -> None:
    run = start(tmp_path, make_order(tmp_path))
    next(runs.carry_out(run, make_work(run, Reviewer())))

    page = page_of(run, tmp_path)

    assert "1 of 6 reviews are done, so there is no conclusion yet" in text_of(page)
    assert "Too close to call" not in page
    assert json.loads((run.folder / "results.json").read_text())["gaps"] == []


def test_a_page_can_be_made_before_any_review_is_finished(tmp_path: Path) -> None:
    run = start(tmp_path, make_order(tmp_path))

    assert "0 of 6 reviews are done" in text_of(page_of(run, tmp_path))


def test_scores_are_worked_out_again_from_the_saved_findings(tmp_path: Path) -> None:
    run = finish(tmp_path, {})
    page_of(run, tmp_path)
    results = run.folder / "results.json"
    assert json.loads(results.read_text())["setups"][1]["bugs_per_review"] == 0
    for saved in runs.saved_reviews(run):
        if saved.planned.setup == "a":
            (saved.folder / "findings.txt").write_text(json.dumps([finding(1), finding(4)]))

    page_of(run, tmp_path)

    a = json.loads(results.read_text())["setups"][1]
    assert a["bugs_per_review"] == 2
    assert a["runs_that_found"]["bug-4"] == 2


def test_failed_tries_are_in_the_total_but_not_in_the_cost_of_a_review(tmp_path: Path) -> None:
    run = finish(tmp_path, {})
    lost = run.folder / "reviews" / run.plan[0].id / "attempt-9"
    lost.mkdir()
    calls = (runs.saved_reviews(run)[0].folder / "calls.jsonl").read_text()
    (lost / "calls.jsonl").write_text(calls)

    page_of(run, tmp_path)

    data = json.loads((run.folder / "results.json").read_text())
    assert data["total_spent_usd"] == pytest.approx(0.7)
    assert [setup["cost_per_review_usd"] for setup in data["setups"]] == pytest.approx([0.1] * 3)


def test_unreadable_and_look_alike_findings_are_explained(tmp_path: Path) -> None:
    look_alike = {"file": "safe.py", "line": 5, "problem": "rounds"}
    run = finish(tmp_path, {"a": done("not json"), "b": review_with(look_alike)})

    text = text_of(page_of(run, tmp_path))

    assert "could not be read" in text
    assert "look-alike: Rounding that is safe" in text


def test_an_old_run_is_not_scored_against_a_task_that_has_changed(tmp_path: Path) -> None:
    run = finish(tmp_path, {})
    task = make_task(tmp_path)
    page = write_results(run, task)
    page.write_text("the saved page")

    with pytest.raises(UserError, match="task has changed"):
        write_results(run, replace(task, fingerprint="task-2"))

    assert page.read_text() == "the saved page"


def test_the_page_says_in_how_many_runs_each_skill_loaded(tmp_path: Path) -> None:
    order = make_order(tmp_path)
    run = start(tmp_path, order)
    carry_out(run, Reviewer(has_skill=True))

    text = text_of(page_of(run, tmp_path))

    assert text.count("Skill loaded") == 4
    assert "did not load" not in text


def test_the_simulation_figure_is_given_only_for_five_runs(tmp_path: Path) -> None:
    two = finish(tmp_path, {})
    five = start(tmp_path, make_order(tmp_path, runs_each=5))

    assert "about 3%" not in page_of(two, tmp_path)
    assert "about 3%" in page_of(five, tmp_path)


def test_the_page_counts_the_reviews_that_had_to_be_told_to_go_on(tmp_path: Path) -> None:
    run = finish(tmp_path, {"b": done(told_to_go_on=True)})

    text = text_of(page_of(run, tmp_path))

    assert "Reviews where it had to be told to go on 0 of 2 2 of 2 up from 0 0 of 2" in text
    assert text.count("Told to go on") == 2
    assert "it is told once that nobody can answer" in text
    data = json.loads((run.folder / "results.json").read_text())
    assert [setup["runs_told_to_go_on"] for setup in data["setups"]] == [0, 0, 2]
    assert sum(review["told_to_go_on"] for review in data["reviews"]) == 2


def test_a_run_from_before_there_was_a_reply_claims_nothing_about_it(tmp_path: Path) -> None:
    run = finish(tmp_path, {})
    forget_the_reply(run)

    text = text_of(page_of(run, tmp_path))

    assert "Reviews where it had to be told to go on – – –" in text
    assert "it is told once" not in text


def test_the_page_says_how_much_the_model_was_set_to_think(tmp_path: Path) -> None:
    order = make_order(tmp_path)
    less = replace(order.settings, model=replace(order.settings.model, thinking="low"))
    run = start(tmp_path, replace(order, settings=less))
    carry_out(run, Reviewer())

    text = text_of(page_of(run, tmp_path))

    assert "Model flash, low thinking Finished" in text
    assert "asked to think at the level “low” in every setup" in text
    assert json.loads((run.folder / "results.json").read_text())["model"]["thinking"] == "low"


def test_without_that_setting_the_page_claims_nothing_about_thinking(tmp_path: Path) -> None:
    text = text_of(page_of(finish(tmp_path, {}), tmp_path))

    assert "Model flash Finished" in text
    assert "thinking" not in text
