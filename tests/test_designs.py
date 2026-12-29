import json
import re
from pathlib import Path

import pytest

from openskillsbench import tasks
from openskillsbench.designs import FONTS_LIST, assignment, prompt_for
from openskillsbench.model import Brief, BriefSet, PlannedReview, UserError


def briefs_of(task_id: str, *chosen: str) -> BriefSet:
    task = tasks.load_task(task_id, chosen)
    assert isinstance(task, BriefSet)
    return task


def words_to_say(brief: Brief) -> int:
    """How it should look takes about as many words for a hero as for a page."""
    return len(brief.text.partition("**How it should look:**")[0].split())


def pages(*chosen: str) -> BriefSet:
    return briefs_of("pages", *chosen)


ASKED_FOR = ["real-estate", "todo-app", "passport-office"]


def test_the_task_holds_ten_briefs_that_each_ask_for_something_that_works() -> None:
    task = pages()

    assert len(task.briefs) == 10
    assert {brief.kind for brief in task.briefs} == {"landing page", "component"}
    assert all("**What has to work:**" in brief.text for brief in task.briefs)
    assert len({prompt_for(brief) for brief in task.briefs}) == 10


def test_the_briefs_are_for_different_businesses() -> None:
    heroes, whole = ([brief.id for brief in briefs_of(name).briefs] for name in ("heroes", "pages"))

    # The first ones are ticked in the app. Only these are there as a hero and as a whole page.
    assert heroes[:3] == whole[:3] == ASKED_FOR
    assert set(heroes) & set(whole) == set(ASKED_FOR)


@pytest.mark.parametrize("name", ["heroes", "pages"])
def test_every_brief_says_how_it_should_look_and_no_font_is_named(name: str) -> None:
    families = dict.fromkeys(re.findall(r'font-family:"([^"]+)"', FONTS_LIST.read_text()))
    a_family = re.compile(rf"\b({'|'.join(map(re.escape, families))})\b", re.IGNORECASE)

    briefs = briefs_of(name).briefs

    looks = [brief.text.partition("**How it should look:** ")[2].strip() for brief in briefs]
    assert all(20 <= len(look.split()) <= 60 for look in looks)
    assert len(set(looks)) == len(briefs)
    for brief in briefs:
        assert "The brief says how it should look." in prompt_for(brief)
        assert not a_family.search(prompt_for(brief) + brief.text)


def test_some_briefs_can_be_chosen_and_make_another_task() -> None:
    some = pages("recipe", "ferry")

    assert [brief.id for brief in some.briefs] == ["ferry", "recipe"]
    assert some.fingerprint != pages().fingerprint
    assert some.fingerprint == pages("ferry", "recipe").fingerprint
    with pytest.raises(UserError, match="has no brief called unknown"):
        pages("ferry", "unknown")


def test_the_agent_gets_the_brief_and_nothing_about_how_it_is_judged(tmp_path: Path) -> None:
    given = assignment(pages(), tmp_path, PlannedReview(1, "a", 1, "ferry"))

    files = [path for path in given.workspace.rglob("*") if ".git" not in path.parts]
    assert [path.name for path in files if path.is_file()] == ["brief.md"]
    assert "Skerry Line" in (given.workspace / "brief.md").read_text()
    assert given.answer_file == "index.html"
    assert given.needs_browser
    for word in ("contrast", "judge", "rank", "compare", "skill"):
        assert word not in given.prompt.lower()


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
    shortest_page = min(words_to_say(brief) for brief in pages().briefs)
    for brief in heroes.briefs:
        assert words_to_say(brief) < shortest_page * 0.6
        assert "- Button: " in brief.text
        assert "Build only the hero" in prompt_for(brief)
        assert "without scrolling" in prompt_for(brief)


def test_a_hero_gets_the_same_rules_as_a_page_but_another_job() -> None:
    hero, page = (briefs_of(name, "todo-app").briefs[0] for name in ("heroes", "pages"))

    shared = "Write it as one file"
    assert prompt_for(hero).partition(shared)[2] == prompt_for(page).partition(shared)[2] != ""
    assert "hero" not in prompt_for(page)
    assert briefs_of("heroes", "todo-app").fingerprint != pages("todo-app").fingerprint
