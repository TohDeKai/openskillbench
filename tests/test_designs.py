import json
import re
from pathlib import Path

import pytest

from openskillsbench import tasks
from openskillsbench.designs import FONTS_LIST, assignment, prompt_for
from openskillsbench.model import BriefSet, PlannedReview, UserError


def briefs_of(task_id: str, *chosen: str) -> BriefSet:
    task = tasks.load_task(task_id, chosen)
    assert isinstance(task, BriefSet)
    return task


def pages(*chosen: str) -> BriefSet:
    return briefs_of("pages", *chosen)


def test_the_task_holds_ten_briefs_that_each_ask_for_something_that_works() -> None:
    task = pages()

    assert len(task.briefs) == 10
    assert {brief.kind for brief in task.briefs} == {"landing page", "component"}
    assert all("**What has to work:**" in brief.text for brief in task.briefs)
    assert len({prompt_for(brief) for brief in task.briefs}) == 10


def test_some_briefs_can_be_chosen_and_make_another_task() -> None:
    some = pages("recipe", "bakery")

    assert [brief.id for brief in some.briefs] == ["bakery", "recipe"]
    assert some.fingerprint != pages().fingerprint
    assert some.fingerprint == pages("bakery", "recipe").fingerprint
    with pytest.raises(UserError, match="has no brief called unknown"):
        pages("bakery", "unknown")


def test_the_agent_gets_the_brief_and_nothing_about_how_it_is_judged(tmp_path: Path) -> None:
    given = assignment(pages(), tmp_path, PlannedReview(1, "a", 1, "ferry"))

    files = [path for path in given.workspace.rglob("*") if ".git" not in path.parts]
    assert [path.name for path in files if path.is_file()] == ["brief.md"]
    assert "Skerry Line" in (given.workspace / "brief.md").read_text()
    assert given.answer_file == "index.html"
    assert given.needs_browser
    for word in ("contrast", "judge", "rank", "compare", "skill"):
        assert word not in given.prompt.lower()


def test_the_prompt_names_the_fonts_that_a_live_page_gets() -> None:
    families = dict.fromkeys(re.findall(r'font-family:"([^"]+)"', FONTS_LIST.read_text()))

    prompt = prompt_for(pages().briefs[0])

    assert all(family in prompt for family in families)


def test_a_damaged_task_is_a_plain_message(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "broken").mkdir()
    about = {"title": "Broken", "briefs": [{"id": "lost", "kind": "component", "title": "Lost"}]}
    (tmp_path / "broken/task.json").write_text(json.dumps(about))
    monkeypatch.setattr(tasks, "TASKS_FOLDER", tmp_path)

    with pytest.raises(UserError, match="cannot be read"):
        tasks.load_task("broken")


def test_the_heroes_are_ten_short_briefs_for_one_screen_each() -> None:
    heroes = briefs_of("heroes")

    assert len(heroes.briefs) == 10
    assert {brief.kind for brief in heroes.briefs} == {"hero"}
    assert len({brief.text for brief in heroes.briefs}) == 10
    shortest_page = min(len(brief.text.split()) for brief in pages().briefs)
    for brief in heroes.briefs:
        assert len(brief.text.split()) < shortest_page * 0.6
        assert "- Button: " in brief.text
        assert "Build only the hero" in prompt_for(brief)
        assert "without scrolling" in prompt_for(brief)


def test_a_hero_gets_the_same_rules_as_a_page_but_another_job() -> None:
    hero, page = (briefs_of(name, "bakery").briefs[0] for name in ("heroes", "pages"))

    shared = "There is no internet here"
    assert prompt_for(hero).partition(shared)[2] == prompt_for(page).partition(shared)[2] != ""
    assert "hero" not in prompt_for(page)
    assert briefs_of("heroes", "bakery").fingerprint != pages("bakery").fingerprint
