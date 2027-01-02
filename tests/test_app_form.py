import tomllib
from dataclasses import replace
from pathlib import Path

import pytest
from test_app_library import add_skill

from openskillsbench import settings as settings_file
from openskillsbench.app import form
from openskillsbench.app.form import DEEPSEEK, FormError, Offer, Values
from openskillsbench.app.library import Baseline, InstalledSkill
from openskillsbench.model import Model, Prices, Settings, UserError

OTHER = Model(
    address="https://models.example.com/v1",
    name="small",
    key_variable="SMALL_KEY",
    key_header="bearer",
    prices=Prices(1.0, 2.0, 0.5, 4.0),
)
LOCAL = Model(
    address="http://localhost:8080",
    name="qwen",
    key_variable="",
    key_header="x-api-key",
    prices=Prices(0, 0, 0, 0),
    context=65_536,
)
TITLES = (("3674", "nicer-arrays"), ("abc387_f", "Count Arrays"), ("arc195_b", "Uniform Sum"))
EXAMPLE = Path(__file__).parent.parent / "examples/deepseek.toml"


@pytest.fixture(autouse=True)
def downloaded(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(form, "read_titles", lambda folder: TITLES)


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
    found = errors({**typed, "skill_b": typed["skill_a"], "part": []}, offer)

    assert "same folder twice" in found["skill_b"]
    assert "at least one brief" in found["part"]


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


def test_a_model_on_this_computer_needs_only_an_address_a_name_and_its_context(
    typed: dict[str, list[str]], offer: Offer, tmp_path: Path
) -> None:
    local = {
        "model": ["local"],
        "local_address": ["http://localhost:8080/"],
        "local_name": ["qwen"],
        "context": ["65536"],
    }

    wanted = form.read({**typed, **local}, offer, tmp_path)

    assert wanted.settings.model == replace(LOCAL, thinking="low")
    assert not wanted.made_up
    # A key that is still in its hidden field goes nowhere.
    assert form.typed_key({**typed, **local, "key": ["sk-1"]}, offer) is None


@pytest.mark.parametrize(
    ("name", "value", "says"),
    [
        ("local_address", "https://api.example.com", "Another model"),
        ("local_address", "localhost:8080", "http://localhost:11434"),
        ("local_address", "http://localhost:8080/v1", "without /v1"),
        ("local_name", "", "Type the name"),
        ("context", "", "whole number"),
        ("context", "32768", "at least 64,000"),
    ],
)
def test_says_what_is_wrong_with_a_model_on_this_computer_at_its_own_field(
    typed: dict[str, list[str]], offer: Offer, name: str, value: str, says: str
) -> None:
    local = {
        "model": ["local"],
        "local_address": ["http://localhost:8080"],
        "local_name": ["qwen"],
        "context": ["65536"],
    }

    found = errors({**typed, **local, name: [value]}, offer)

    assert found.keys() == {name}
    assert says in found[name]


def test_another_model_may_be_reached_through_a_program_on_this_computer(
    typed: dict[str, list[str]], offer: Offer, tmp_path: Path
) -> None:
    prices = {f"price_{name}": ["1"] for name in ("input", "output", "cache_read", "cache_write")}
    other = {"model": ["other"], "address": ["http://localhost:4000"], "name": ["some-model"]}

    model = form.read({**typed, **prices, **other}, offer, tmp_path).settings.model

    assert model.address == "http://localhost:4000"
    assert model.key_variable == form.OTHER_KEY
    assert model.context is None


def test_a_free_model_on_this_computer_is_sent_to_the_choice_that_asks_for_its_context(
    typed: dict[str, list[str]], offer: Offer
) -> None:
    prices = {f"price_{name}": ["0"] for name in ("input", "output", "cache_read", "cache_write")}
    other = {"model": ["other"], "address": ["http://localhost:4000"], "name": ["some-model"]}

    found = errors({**typed, **prices, **other}, offer)

    assert found.keys() == {"address"}
    assert "A model on this computer" in found["address"]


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
@pytest.mark.parametrize("model", [DEEPSEEK, OTHER, LOCAL])
def test_the_form_of_a_saved_run_asks_for_exactly_the_same_again(
    typed: Values, offer: Offer, tmp_path: Path, model: Model, thinking: str | None
) -> None:
    offer = form.make_offer(offer.skills, [LOCAL, DEEPSEEK, OTHER])
    start = form.read(typed, offer, tmp_path).settings
    saved = replace(start, model=replace(model, thinking=thinking), runs=3)  # type: ignore[arg-type]

    again = form.read(form.fill(saved, offer, made_up=False, only=None), offer, tmp_path)

    assert again.settings == saved
    assert not again.made_up


def test_a_saved_model_on_this_computer_that_is_no_longer_offered_fills_in_its_own_fields(
    typed: Values, offer: Offer, tmp_path: Path
) -> None:
    saved = replace(form.read(typed, offer, tmp_path).settings, model=LOCAL)

    again = form.fill(saved, offer, made_up=False, only=None)

    assert again["model"] == ["local"]
    assert form.read(again, offer, tmp_path).settings == saved


def test_the_form_of_a_saved_free_trial_and_of_a_task_with_problems_can_be_filled_in(
    typed: Values, offer: Offer, tmp_path: Path
) -> None:
    start: Settings = form.read(typed, offer, tmp_path).settings
    problems = replace(start, task="hard-problems", problems=("abc387_f", "3674"))

    again = form.read(form.fill(problems, offer, made_up=True, only="none"), offer, tmp_path)

    assert again.made_up
    assert again.only == "none"
    assert again.settings.problems == ("3674", "abc387_f")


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


def test_a_new_form_has_no_skill_chosen(offer: Offer) -> None:
    empty = form.first_values(offer)

    assert not {"skill_a", "skill_b"} & empty.keys()
    assert errors(empty, offer).keys() >= {"skill_a", "skill_b"}


def test_a_new_form_keeps_the_model_and_task_of_the_last_run_but_not_its_skills(
    typed: Values, offer: Offer, tmp_path: Path
) -> None:
    offer = form.make_offer(offer.skills, [OTHER, DEEPSEEK])
    last = replace(form.read({**typed, "task": ["refunds"]}, offer, tmp_path).settings, model=OTHER)

    again = form.without_skills(form.fill(last, offer, made_up=False, only=None))

    assert (again["skill_a"], again["skill_b"]) == ([""], [""])
    assert again["task"] == ["refunds"]
    assert again["model"] == [form.model_id(OTHER)]
    assert errors(again, offer).keys() == {"skill_a", "skill_b"}


def easy_models(offer: Offer) -> dict[str, list[tuple[str, float, bool]]]:
    return {
        task.id: [(it.model, it.found, it.is_ours) for it in task.too_easy]
        for task in offer.tasks
        if task.too_easy
    }


def test_the_review_tasks_are_too_easy_for_deepseek_as_measured_for_the_readme(
    offer: Offer,
) -> None:
    assert easy_models(offer) == {
        "pauses": [("deepseek-flash", 17.4, True)],
        "refunds": [("deepseek-flash", 5.8, True)],
    }


def test_a_result_from_this_computer_counts_before_the_measured_one(offer: Offer) -> None:
    found = (
        Baseline("refunds", "deepseek-flash", 3.4, 6, 5),
        Baseline("pauses", "deepseek-flash", 18, 18, 1),
        Baseline("bug-reports", "small", 12, 12, 24),
        Baseline("refunds", "small", 4.9, 6, 5),
    )

    shown = easy_models(form.make_offer(offer.skills, [DEEPSEEK], found=found))

    assert shown == {
        "pauses": [("deepseek-flash", 18, False)],
        "bug-reports": [("small", 12, False)],
    }


def parts_of(offer: Offer, task_id: str) -> list[str]:
    return [part.id for task in offer.tasks if task.id == task_id for part in task.parts]


@pytest.mark.parametrize("task", ["bug-reports", "hard-problems"])
def test_all_parts_without_a_skill_are_measured_and_ticked_ones_are_compared(
    typed: dict[str, list[str]], offer: Offer, tmp_path: Path, task: str
) -> None:
    every = parts_of(offer, task)
    measured = form.read({**typed, "task": [task]}, offer, tmp_path)
    ticked = {"part": [f"{task}/{name}" for name in every[:2]]}
    some = form.read({**typed, **ticked, "task": [task]}, offer, tmp_path)
    compared = form.read({**typed, "only": [], "task": [task]}, offer, tmp_path)

    # Nobody knows yet which ones a model gets right without help, so that comes first.
    assert (measured.only, measured.settings.problems) == ("none", ())
    assert (some.only, some.settings.problems) == ("none", tuple(every[:2]))
    assert (compared.only, compared.settings.problems) == (None, tuple(every))


@pytest.mark.parametrize(("task", "part"), [("bug-reports", "bug"), ("hard-problems", "problem")])
def test_a_part_must_be_ticked(
    typed: dict[str, list[str]], offer: Offer, task: str, part: str
) -> None:
    found = errors({**typed, "task": [task], "part": ["heroes/passport"]}, offer)

    assert found == {"part": f"Tick at least one {part}."}


@pytest.mark.parametrize("task", ["bug-reports", "hard-problems"])
@pytest.mark.parametrize("count", [0, 2])
def test_the_form_of_a_saved_run_with_parts_asks_for_the_same_again(
    typed: Values, offer: Offer, tmp_path: Path, count: int, task: str
) -> None:
    start = form.read(typed, offer, tmp_path).settings
    saved = replace(start, task=task, problems=tuple(parts_of(offer, task)[:count]))

    filled = form.fill(saved, offer, made_up=True, only=None)
    again = form.read(filled, offer, tmp_path)

    assert again.settings.problems == saved.problems
    # Without names it can only have been measured.
    assert again.only == ("none" if count == 0 else None)


def test_problems_that_are_not_downloaded_yet_say_how_to_get_them(
    typed: Values, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def missing(folder: Path) -> None:
        raise UserError("They are not on this computer yet.")

    monkeypatch.setattr(form, "read_titles", missing)
    offer = form.make_offer((), ())

    task = next(it for it in offer.tasks if it.id == "hard-problems")
    assert (task.parts, task.missing) == ((), "They are not on this computer yet.")
    # Loading the task then says so again, instead of asking for a tick that is not there.
    folders = {"skill_a": ["/skills/a"], "skill_b": ["/skills/b"]}
    wanted = form.read({**typed, **folders, "task": ["hard-problems"]}, offer, tmp_path)
    assert wanted.settings.problems == ()
