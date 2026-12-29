import tomllib
from dataclasses import replace
from pathlib import Path

import pytest
from test_app_library import add_skill

from openskillsbench import settings as settings_file
from openskillsbench.app import form
from openskillsbench.app.form import DEEPSEEK, FormError, Offer, Values
from openskillsbench.app.library import InstalledSkill
from openskillsbench.model import Model, Prices, Settings

OTHER = Model(
    address="https://models.example.com/v1",
    name="small",
    key_variable="SMALL_KEY",
    key_header="bearer",
    prices=Prices(1.0, 2.0, 0.5, 4.0),
)
EXAMPLE = Path(__file__).parent.parent / "examples/deepseek.toml"


@pytest.fixture
def offer(tmp_path: Path) -> Offer:
    skills = tuple(
        InstalledSkill(f"{name} (Claude Code)", add_skill(tmp_path / "home" / name))
        for name in ("careful", "quick")
    )
    return form.make_offer(skills, [DEEPSEEK, OTHER])


@pytest.fixture
def typed(offer: Offer) -> dict[str, list[str]]:
    return {
        **{name: list(values) for name, values in form.first_values(offer).items()},
        "skill_a": ["careful (Claude Code)"],
        "skill_b": ["quick (Claude Code)"],
    }


def errors(values: Values, offer: Offer, folder: Path = Path()) -> dict[str, str]:
    with pytest.raises(FormError) as caught:
        form.read(values, offer, folder)
    return dict(caught.value.errors)


def test_a_first_comparison_is_free_and_small(typed: Values, offer: Offer, tmp_path: Path) -> None:
    wanted = form.read(typed, offer, tmp_path)

    assert wanted.made_up
    assert wanted.settings.task == "heroes"
    assert len(wanted.settings.problems) == 3
    assert wanted.settings.runs == 1
    assert [folder.name for folder in wanted.settings.skills] == ["careful", "quick"]


def test_the_deepseek_choice_is_the_same_as_in_the_example_file() -> None:
    raw = tomllib.loads(EXAMPLE.read_text())
    example = settings_file.parse_settings(raw, EXAMPLE.parent)

    assert example.model == DEEPSEEK


def test_a_skill_can_be_given_by_its_folder(
    typed: dict[str, list[str]], offer: Offer, tmp_path: Path
) -> None:
    own = add_skill(tmp_path / "work/own")

    wanted = form.read({**typed, "skill_b": [str(own)]}, offer, tmp_path)
    beside = form.read({**typed, "skill_b": ["work/own"]}, offer, tmp_path)

    assert wanted.settings.skills[1] == beside.settings.skills[1] == own.resolve()


def test_every_field_with_a_problem_says_what_to_do(
    typed: dict[str, list[str]], offer: Offer
) -> None:
    wrong = {
        "skill_a": [""],
        "skill_b": [" "],
        "task": ["cooking"],
        "runs": ["2.5"],
        "total": ["0"],
        "per_review": ["nan"],
        "minutes": ["soon"],
        "thinking": ["hardest"],
        "model": ["gone"],
    }

    found = errors({**typed, **wrong}, offer)

    assert found.keys() == wrong.keys()
    assert found["runs"] == "Type a whole number above zero."
    assert found["total"] == found["per_review"] == "Type a number above zero."


def test_the_same_skill_twice_and_no_brief_are_refused(
    typed: dict[str, list[str]], offer: Offer
) -> None:
    found = errors({**typed, "skill_b": typed["skill_a"], "brief": []}, offer)

    assert "same folder twice" in found["skill_b"]
    assert "at least one brief" in found["brief"]


def test_another_model_needs_a_safe_address_a_name_and_prices(
    typed: dict[str, list[str]], offer: Offer
) -> None:
    other = {
        "model": ["other"],
        "address": ["http://models.example.com"],
        "name": [""],
        "price_input": [""],
        "price_output": ["-1"],
        "price_cache_read": ["0"],
        "price_cache_write": ["0"],
    }

    found = errors({**typed, **other}, offer)

    assert found.keys() == {"address", "name", "price_input", "price_output"}
    assert found["address"].startswith("The address must start with https://")


def test_another_model_never_gets_the_key_that_was_set_for_a_known_one(
    typed: dict[str, list[str]], offer: Offer, tmp_path: Path
) -> None:
    prices = {f"price_{name}": ["1"] for name in ("input", "output", "cache_read", "cache_write")}
    other = {"model": ["other"], "address": ["https://x.example"], "name": [DEEPSEEK.name]}

    wanted = form.read({**typed, **prices, **other}, offer, tmp_path)

    assert wanted.settings.model.address == "https://x.example"
    assert wanted.settings.model.key_variable not in (DEEPSEEK.key_variable, OTHER.key_variable)


def test_a_key_with_a_space_or_a_line_break_is_refused_without_showing_it(
    typed: dict[str, list[str]], offer: Offer
) -> None:
    found = errors({**typed, "model": [form.model_id(OTHER)], "key": ["sk-secret 1"]}, offer)

    assert found.keys() == {"key"}
    assert "secret" not in found["key"]


@pytest.mark.parametrize("thinking", [None, "low"])
@pytest.mark.parametrize("model", [DEEPSEEK, OTHER])
def test_the_form_of_a_saved_run_asks_for_exactly_the_same_again(
    typed: Values, offer: Offer, tmp_path: Path, model: Model, thinking: str | None
) -> None:
    start = form.read(typed, offer, tmp_path).settings
    saved = replace(start, model=replace(model, thinking=thinking), runs=3)  # type: ignore[arg-type]

    again = form.read(form.fill(saved, offer, made_up=False, only=None), offer, tmp_path)

    assert again.settings == saved
    assert not again.made_up


def test_the_form_of_a_saved_free_trial_and_of_a_task_with_problems_can_be_filled_in(
    typed: Values, offer: Offer, tmp_path: Path
) -> None:
    start: Settings = form.read(typed, offer, tmp_path).settings
    problems = replace(start, task="hard-problems", problems=("abc387_f", "3674"))

    again = form.read(form.fill(problems, offer, made_up=True, only="none"), offer, tmp_path)

    assert again.made_up
    assert again.only == "none"
    assert again.settings.problems == ("abc387_f", "3674")


def test_the_form_of_a_saved_run_leaves_what_it_did_not_use_as_in_an_empty_form(
    typed: Values, offer: Offer, tmp_path: Path
) -> None:
    review = form.read({**typed, "task": ["refunds"]}, offer, tmp_path).settings
    again = form.fill(review, offer, made_up=True, only=None)

    # Someone who now switches to a design task or to another model starts from clean fields.
    switched = form.read({**again, "task": ["pages"]}, offer, tmp_path)
    assert len(switched.settings.problems) == 3
    assert not {"address", "name", "price_input"} & again.keys()
    assert again["send_key_as"] == ["x-api-key"]
