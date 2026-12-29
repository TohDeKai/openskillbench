"""What the form shows for tasks whose parts can be tried without a skill first."""

import html
import re
from collections.abc import Mapping
from pathlib import Path

import pytest

from openskillsbench.app import form
from openskillsbench.app.form_page import form_page
from openskillsbench.app.layout import Frame
from openskillsbench.app.library import Measured
from openskillsbench.model import UserError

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
