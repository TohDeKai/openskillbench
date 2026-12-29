import json
from dataclasses import replace
from pathlib import Path

import pytest
from design_files import finish, small_set
from test_runs import Reviewer, carry_out, make_order, make_work, start

from openskillsbench import runs
from openskillsbench.app import library
from openskillsbench.app.library import MAX_ABOUT, Standing, installed_skills, past_runs
from openskillsbench.designs.choices import Choices, save_choices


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
