"""What the form shows for tasks whose parts can be tried without a skill first."""

import html
import re
from collections.abc import Mapping
from pathlib import Path

import pytest

from openskillsbench.app import form
from openskillsbench.app.form_page import form_page
from openskillsbench.app.layout import Frame
from openskillsbench.app.library import Baseline, InstalledSkill, Measured
from openskillsbench.model import UserError
from openskillsbench.tasks import Kind

TITLES = (("3674", "nicer-arrays"), ("abc387_f", "Count <Arrays>"), ("arc195_b", "Uniform Sum"))
WRONG = Measured("hard-problems", "flash", ("3674", "gone", "arc195_b"))


@pytest.fixture(autouse=True)
def downloaded(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(form, "read_titles", lambda folder: TITLES)


def page(*measured: Measured, errors: Mapping[str, str] | None = None) -> str:
    offer = form.make_offer((), (), measured)
    values = {**form.first_values(offer), "task": ["hard-problems"]}
    return form_page(Frame("/", "abc"), offer, values, lambda model: "", errors)


def about(shown: str, task: str) -> str:
    """What belongs to one task on the form."""
    return shown.partition(f'value="{task}"')[2].partition('<div class="choice">')[0]


def words(part: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", part)).split())


def test_problems_are_ticked_in_a_list_and_nothing_has_to_be_typed() -> None:
    shown = about(page(), "hard-problems")

    ticks = re.findall(r'name="part"\s+value="([^"]+)"( checked)?', shown)
    assert ticks == [(f"hard-problems/{name}", " checked") for name, _ in TITLES]
    # A title that comes from a web address is made readable. The name is there to find it again.
    assert "Nicer arrays 3674" in words(shown)
    assert "Count &lt;Arrays&gt;" in shown
    assert re.search(r'name="only"\s+value="hard-problems" checked', shown)
    assert 'type="text"' not in shown and "by name" not in shown


@pytest.mark.parametrize("task", ["hard-problems", "bug-reports"])
def test_the_form_says_why_the_first_round_is_without_a_skill(task: str) -> None:
    assert "The first round finds out, without a skill." in words(about(page(), task))


def test_after_the_first_round_a_button_offers_what_the_model_got_wrong() -> None:
    shown = about(page(WRONG), "hard-problems")

    assert "flash got 2 of these 3 wrong" in words(shown)
    assert "Compare skills on these 2" in words(shown)
    assert 'data-tick="hard-problems/3674 hard-problems/arc195_b" data-runs="3"' in shown
    assert "The first round finds out" not in words(shown)
    assert "got 2 of" not in words(about(page(WRONG), "bug-reports"))


def test_problems_that_are_not_downloaded_say_how_to_get_them(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def missing(folder: Path) -> None:
        raise UserError("They are not on this computer yet.")

    monkeypatch.setattr(form, "read_titles", missing)
    shown = about(page(), "hard-problems")
    wrong = about(page(errors={"part": "They are not on this computer yet."}), "hard-problems")

    assert "They are not on this computer yet." in words(shown)
    assert 'name="part"' not in shown
    # Said once, also when it is what stops the comparison.
    assert words(wrong).count("They are not on this computer yet.") == 1
    assert 'role="alert"' in wrong


def test_an_error_about_the_parts_is_shown_only_at_the_task_that_was_chosen() -> None:
    shown = page(errors={"part": "Tick at least one problem."})

    assert shown.count("Tick at least one problem.") == 1
    assert "Tick at least one problem." in about(shown, "hard-problems")


def offered(*found: Baseline, task: str = "heroes", skills: tuple[InstalledSkill, ...] = ()) -> str:
    offer = form.make_offer(skills, (), found=found)
    values = {**form.first_values(offer), "task": [task]}
    return form_page(Frame("/", "abc"), offer, values, lambda model: "")


def test_a_task_that_is_too_easy_says_so_before_it_is_chosen() -> None:
    shown = offered()
    refunds, pauses = about(shown, "refunds"), about(shown, "pauses")

    assert (
        "Too easy for deepseek-flash: without a skill, it found 5.8 of the 6 bugs on average, "
        "in 5 reviews by the makers of openskillsbench." in words(refunds)
    )
    assert "it found 17.4 of the 18 bugs on average" in words(pauses)
    # A screen reader reads it with the choice. A sign and the words say it, not only a colour.
    assert 'aria-describedby="task-refunds-note"' in refunds
    assert '<div class="note" id="task-refunds-note"><svg class="icon"' in refunds
    assert "Too easy" not in words(about(shown, "heroes") + about(shown, "bug-reports"))


def test_a_task_that_was_too_easy_in_a_run_here_says_it_was_yours() -> None:
    shown = offered(
        Baseline("refunds", "flash", 6, 6, 1),
        Baseline("pauses", "flash", 17.96, 18, 5),
        Baseline("bug-reports", "<b>flash</b>", 12, 12, 24),
    )
    reports = about(shown, "bug-reports")

    assert "Too easy for flash: without a skill, it found all 6 bugs, in your one review." in words(
        about(shown, "refunds")
    )
    assert (
        "Too easy for <b>flash</b>: without a skill, it fixed all 12 bugs, in your first round."
        in words(reports)
    )
    assert "it found nearly all 18 bugs on average, in your 5 reviews." in words(
        about(shown, "pauses")
    )
    assert "&lt;b&gt;flash" in reports
    # Its first round is done, so the form does not say that nobody knows yet.
    assert "The first round finds out" not in words(reports)


@pytest.mark.parametrize(
    ("task", "choose"),
    [
        ("heroes", "Choose a design skill"),
        ("refunds", "Choose a code review skill"),
        ("bug-reports", "Choose a debugging skill"),
        ("hard-problems", "Choose a programming skill"),
        ("", "Choose a skill"),
    ],
)
def test_the_skill_fields_start_empty_and_ask_for_a_skill_for_the_task(
    task: str, choose: str
) -> None:
    shown = offered(task=task)

    for name in ("skill_a", "skill_b"):
        field = shown.partition(f'id="{name}"')[2].partition(">")[0]
        assert 'value=""' in field
        assert f'placeholder="{choose}"' in field


def test_the_script_learns_which_skills_fit_each_kind_of_task() -> None:
    skills = (
        InstalledSkill("careful (Codex)", Path("/a"), "", frozenset({Kind.DESIGNS, Kind.BUGS})),
        InstalledSkill("caveman (Codex)", Path("/b")),
    )
    shown = offered(skills=skills)
    refunds = shown.partition('value="refunds"')[2].partition(">")[0]

    assert '<option value="careful (Codex)" data-about="" data-fits="bugs designs">' in shown
    assert '<option value="caveman (Codex)" data-about="" data-fits="">' in shown
    assert 'data-kind="bugs" data-choose="Choose a code review skill"' in refunds
    assert 'data-fitting="look like code review skills"' in refunds
    assert 'data-fitting-one="looks like a code review skill"' in refunds
    misfit = "By its name and description, this does not look like a code review skill."
    assert f'data-misfit="{misfit}"' in refunds
    assert '<template id="misfit-sign"><svg class="icon"' in shown
