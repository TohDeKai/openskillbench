import json
from dataclasses import replace
from pathlib import Path

import pytest
from design_files import finish, small_set
from test_runs import Reviewer, carry_out, make_order, make_work, start

from openskillsbench import runs
from openskillsbench.app import library
from openskillsbench.app.library import (
    MAX_ABOUT,
    Baseline,
    Measured,
    Standing,
    baselines,
    installed_skills,
    measured,
    past_runs,
)
from openskillsbench.designs.choices import Choices, save_choices
from openskillsbench.tasks import Kind


@pytest.fixture(autouse=True)
def same_tasks(monkeypatch: pytest.MonkeyPatch) -> None:
    """The made-up runs here have made-up tasks, which count as unchanged."""
    monkeypatch.setattr(library, "is_changed", lambda run: False)


def add_skill(folder: Path) -> Path:
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text(f"---\nname: {folder.name}\ndescription: Helps.\n---\n")
    return folder


def test_skills_are_found_where_agents_and_their_plugins_keep_them(tmp_path: Path) -> None:
    plugin = tmp_path / ".claude/plugins/cache/shop/pack/1.0"
    old = add_skill(tmp_path / ".claude/plugins/cache/shop/pack/0.9/skills/design")
    expected = {
        "polish (Claude Code)": add_skill(tmp_path / ".claude/skills/polish"),
        "design (pack plugin)": add_skill(plugin / "skills/design"),
        "review (Codex)": add_skill(tmp_path / ".codex/skills/.system/review"),
        "write (Agents)": add_skill(tmp_path / ".agents/skills/write"),
    }
    (tmp_path / ".claude/skills/empty").mkdir()
    installed = {"version": 2, "plugins": {"pack@shop": [{"installPath": str(plugin)}]}}
    list_of_plugins = tmp_path / ".claude/plugins/installed_plugins.json"
    list_of_plugins.write_text(json.dumps(installed))

    found = {skill.label: skill.folder for skill in installed_skills(tmp_path)}

    assert found == expected
    assert old not in found.values()


def test_skills_from_the_claude_app_are_found_too(tmp_path: Path) -> None:
    app = tmp_path / library.CLAUDE_APP
    plugins, uploads = app / "account/person/rpm", app / "skills-plugin/person/account"
    left_behind = add_skill(plugins / "plugin_03/skills/gone")
    expected = {
        "caveman (caveman plugin)": add_skill(plugins / "plugin_01/skills/caveman"),
        # Some plugins are one skill, without a folder for it.
        "humanizer (humanizer plugin)": add_skill(plugins / "plugin_02"),
        "own (Claude app)": add_skill(uploads / "skills/own"),
    }
    # The app knows some plugins only by a code. Their own files have the name.
    listed = [{"id": "plugin_01", "name": "a4b36886"}, {"id": "plugin_02", "name": "humanizer"}]
    about = plugins / "plugin_01/.claude-plugin/plugin.json"
    about.parent.mkdir()
    about.write_text('{"name": "caveman"}')
    (plugins / "manifest.json").write_text(json.dumps({"plugins": listed}))

    found = {skill.label: skill.folder for skill in installed_skills(tmp_path)}

    assert found == expected
    assert left_behind not in found.values()


@pytest.mark.parametrize("text", ["", "[]", '{"plugins": [1]}', '{"plugins": [{"id": 1}]}'])
def test_a_strange_list_of_the_claude_app_hides_no_other_skill(tmp_path: Path, text: str) -> None:
    add_skill(tmp_path / ".claude/skills/polish")
    plugins = tmp_path / library.CLAUDE_APP / "account/person/rpm"
    plugins.mkdir(parents=True)
    (plugins / "manifest.json").write_text(text)

    assert [skill.label for skill in installed_skills(tmp_path)] == ["polish (Claude Code)"]


def test_a_skill_comes_with_the_start_of_its_description(tmp_path: Path) -> None:
    skills = tmp_path / ".claude/skills"
    for name, front in {
        "folded": "description: >-\n  Checks a page\n  for faults.",
        "long": f"description: {'word ' * 100}",
        "none": "name: none",
        "number": "description: 7",
        "strange": "description: [",
    }.items():
        (add_skill(skills / name) / "SKILL.md").write_text(f"---\n{front}\n---\n")
    (add_skill(skills / "binary") / "SKILL.md").write_bytes(b"\xff")

    about = {skill.folder.name: skill.about for skill in installed_skills(tmp_path)}

    long = about.pop("long")
    assert long.endswith("word…") and len(long) <= MAX_ABOUT
    # A skill without one is still offered. Choosing it says what is wrong with it.
    assert about == {
        "folded": "Checks a page for faults.",
        "none": "",
        "number": "",
        "strange": "",
        "binary": "",
    }


def test_a_skill_says_which_kinds_of_task_it_seems_made_for(tmp_path: Path) -> None:
    skills = tmp_path / ".claude/skills"
    for name, about in {
        "frontend-design": "Bold pages.",
        "careful": "Reviews the code of a pull request, and finds bugs in it. " * 4,
        "caveman": "Talks like a caveman.",
    }.items():
        (add_skill(skills / name) / "SKILL.md").write_text(f"---\ndescription: {about}\n---\n")

    kinds = {skill.folder.name: skill.kinds for skill in installed_skills(tmp_path)}

    # The whole description counts, not only the start that is shown.
    assert kinds == {
        "frontend-design": {Kind.DESIGNS},
        "careful": {Kind.BUGS, Kind.FIXES},
        "caveman": frozenset(),
    }


def test_a_computer_without_skills_or_with_a_strange_plugin_list_gives_no_skills(
    tmp_path: Path,
) -> None:
    assert installed_skills(tmp_path) == ()
    (tmp_path / ".claude/plugins").mkdir(parents=True)
    (tmp_path / ".claude/plugins/installed_plugins.json").write_text('{"plugins": [1]}')

    assert installed_skills(tmp_path) == ()


def test_past_runs_say_what_can_be_done_with_each_newest_first(tmp_path: Path) -> None:
    root = tmp_path / "runs"
    unfinished = start(tmp_path, make_order(tmp_path))
    next(runs.carry_out(unfinished, make_work(unfinished, Reviewer())))
    finished = start(tmp_path, make_order(tmp_path, 1))
    carry_out(finished, Reviewer())
    (finished.folder / "results.json").write_text('{"answer": ["They are too close to call."]}')
    to_rank = finish(tmp_path, small_set())
    ranked = finish(tmp_path, small_set(3))
    save_choices(ranked, Choices({}, is_revealed=True))
    broken = root / "20990101-000000-00000000"
    broken.mkdir()
    (broken / "run.json").write_text("{")
    (root / "not-a-run").mkdir()

    found = past_runs(root)

    assert [it.id for it in found] == sorted((it.id for it in found), reverse=True)
    by_id = {it.id: it for it in found}
    assert len(by_id) == 5
    assert by_id[unfinished.id].standing is Standing.UNFINISHED
    assert (by_id[unfinished.id].done, by_id[unfinished.id].spent_usd) == (1, 0.1)
    assert by_id[finished.id].standing is Standing.FINISHED
    assert by_id[finished.id].answer == "They are too close to call."
    assert by_id[to_rank.id].standing is Standing.TO_RANK
    assert by_id[ranked.id].standing is Standing.FINISHED
    assert by_id[broken.name].standing is Standing.UNREADABLE
    assert "damaged" in by_id[broken.name].problem


def test_a_run_whose_task_has_changed_can_get_nothing_more(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(library, "is_changed", lambda run: True)
    unfinished = start(tmp_path, make_order(tmp_path))
    finished = start(tmp_path, make_order(tmp_path, 1))
    carry_out(finished, Reviewer())
    to_rank = finish(tmp_path, small_set())

    standing = {it.id: it.standing for it in past_runs(tmp_path / "runs")}

    assert standing == {
        unfinished.id: Standing.CHANGED,
        to_rank.id: Standing.CHANGED,
        finished.id: Standing.FINISHED,
    }


def test_an_answer_is_not_told_before_the_pages_are_ranked(tmp_path: Path) -> None:
    run = finish(tmp_path, small_set())
    (run.folder / "results.json").write_text('{"answer": ["careful cost more."]}')

    (found,) = past_runs(tmp_path / "runs")

    assert found.answer == ""


def test_there_are_no_past_runs_before_the_first_one(tmp_path: Path) -> None:
    assert past_runs(tmp_path / "runs") == ()


def test_equal_runs_in_one_folder_are_told_apart(tmp_path: Path) -> None:
    order = make_order(tmp_path)
    first = start(tmp_path, order)
    second = start(tmp_path, replace(order, stand_in=True))

    assert {it.id for it in past_runs(tmp_path / "runs")} == {first.id, second.id}


def measure(tmp_path: Path, solved: dict[str, int], *, stand_in: bool = False) -> None:
    """A round without a skill, with two tries at each part."""
    order = make_order(tmp_path)
    settings = replace(order.settings, task="hard-problems", problems=())
    run = start(tmp_path, replace(order, settings=settings, stand_in=stand_in))
    tries = [{"setup": setup, "problem": it} for it in solved for setup in ("none", "none", "a")]
    # The other setups are there too, and say nothing about the model on its own.
    setups = [{"id": "none", "times_solved": solved | {"untried": 0}}, {"id": "a"}]
    (run.folder / "results.json").write_text(json.dumps({"setups": setups, "reviews": tries}))


def test_what_a_model_got_wrong_without_a_skill_comes_from_its_newest_round(tmp_path: Path) -> None:
    root = tmp_path / "runs"
    measure(tmp_path, {"old": 0})
    measure(tmp_path, {"always": 2, "sometimes": 1, "never": 0})
    measure(tmp_path, {"made-up": 0}, stand_in=True)

    model = make_order(tmp_path).settings.model.name
    assert measured(past_runs(root)) == (Measured("hard-problems", model, ("sometimes", "never")),)


@pytest.mark.parametrize("results", [None, "{", '{"setups": []}', '{"setups": 1, "reviews": 2}'])
def test_a_round_without_readable_results_offers_nothing(
    tmp_path: Path, results: str | None
) -> None:
    measure(tmp_path, {"never": 0})
    (file,) = (tmp_path / "runs").glob("*/results.json")
    file.unlink() if results is None else file.write_text(results)

    assert measured(past_runs(tmp_path / "runs")) == ()


def test_a_comparison_on_chosen_problems_is_no_first_round(tmp_path: Path) -> None:
    measure(tmp_path, {"never": 0})
    (file,) = (tmp_path / "runs").glob("*/run.json")
    about = json.loads(file.read_text())
    about["settings"]["problems"] = ["never"]
    file.write_text(json.dumps(about))

    assert measured(past_runs(tmp_path / "runs")) == ()


def review(tmp_path: Path, found: list[int], *, task: str = "shop", stand_in: bool = False) -> Path:
    """A review without a skill, which found so many of the 6 bugs each time."""
    order = make_order(tmp_path)
    run = start(tmp_path, replace(order, stand_in=stand_in))
    bugs = {f"bug-{number}": 0 for number in range(6)}
    alone = {
        "id": "none",
        "reviews": len(found),
        "bugs_per_review": sum(found) / len(found) if found else None,
        "runs_that_found": bugs,
    }
    results = {"setups": [alone, {"id": "a"}], "reviews": []}
    (run.folder / "results.json").write_text(json.dumps(results))
    if task != "shop":
        about = json.loads((run.folder / "run.json").read_text())
        about["settings"]["task"] = task
        (run.folder / "run.json").write_text(json.dumps(about))
    return run.folder


def test_what_a_model_finds_without_a_skill_comes_from_its_newest_review(tmp_path: Path) -> None:
    review(tmp_path, [2, 3])
    review(tmp_path, [6, 5, 6, 6, 6])
    review(tmp_path, [1], stand_in=True)
    review(tmp_path, [], task="other")

    model = make_order(tmp_path).settings.model.name
    (found,) = baselines(past_runs(tmp_path / "runs"))
    assert found == Baseline("shop", model, 5.8, 6, 5)
    assert found.is_too_easy


def test_a_task_is_too_easy_only_if_less_than_one_is_left_to_find() -> None:
    assert Baseline("pauses", "flash", 17.4, 18, 5).is_too_easy
    assert not Baseline("refunds", "flash", 5.0, 6, 5).is_too_easy
    assert not Baseline("refunds", "flash", 3.2, 6, 5).is_too_easy


def test_a_first_round_counts_only_the_parts_that_were_right_every_time(tmp_path: Path) -> None:
    measure(tmp_path, {"always": 2, "sometimes": 1})
    model = make_order(tmp_path).settings.model.name
    # The part that was never tried is not right either.
    assert baselines(past_runs(tmp_path / "runs")) == (Baseline("hard-problems", model, 1, 3, 4),)

    measure(tmp_path, {"always": 2, "also": 2})
    (newest,) = baselines(past_runs(tmp_path / "runs"))
    assert (newest.found, newest.most) == (2, 3)
    assert not newest.is_too_easy


def test_a_round_that_got_every_part_right_is_too_easy(tmp_path: Path) -> None:
    measure(tmp_path, {"always": 2, "also": 2})
    (file,) = (tmp_path / "runs").glob("*/results.json")
    results = json.loads(file.read_text())
    results["setups"][0]["times_solved"].pop("untried")
    file.write_text(json.dumps(results))

    (found,) = baselines(past_runs(tmp_path / "runs"))
    assert (found.found, found.most, found.tries) == (2, 2, 4)
    assert found.is_too_easy


@pytest.mark.parametrize("results", [None, "{", '{"setups": []}', '{"setups": [{"id": "none"}]}'])
def test_results_that_cannot_be_read_say_nothing_about_the_model(
    tmp_path: Path, results: str | None
) -> None:
    folder = review(tmp_path, [6])
    file = folder / "results.json"
    file.unlink() if results is None else file.write_text(results)

    assert baselines(past_runs(tmp_path / "runs")) == ()


def test_a_comparison_on_chosen_parts_or_of_a_changed_task_says_nothing_about_all_of_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    measure(tmp_path, {"always": 2})
    (file,) = (tmp_path / "runs").glob("*/run.json")
    about = json.loads(file.read_text())
    about["settings"]["problems"] = ["always"]
    file.write_text(json.dumps(about))
    assert baselines(past_runs(tmp_path / "runs")) == ()

    review(tmp_path, [6])
    monkeypatch.setattr(library, "is_changed", lambda run: True)
    assert baselines(past_runs(tmp_path / "runs")) == ()
