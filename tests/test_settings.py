import tomllib
from pathlib import Path

import pytest

from openskillsbench.model import Limits, Model, Prices, Settings, UserError
from openskillsbench.settings import load_settings

GOOD = """
skills = ["one", "two"]
runs = 5
task = "refunds"
[model]
address = "https://api.example.com/anthropic"
name = "some-model"
key = "SOME_API_KEY"
[prices]
input = 0.30
cache_write = 0
cache_read = 0.006
output = 1.20
[limits]
total = 5.00
per_review = 0.50
minutes = 15
"""
LOCAL = """
skills = ["one", "two"]
runs = 5
task = "refunds"
[model]
address = "http://localhost:8080"
name = "some-model"
context = 65536
[limits]
minutes = 60
"""


PRICED = "[prices]\ninput = 1\ncache_write = 1\ncache_read = 1\noutput = 1\n[limits]"


def load(folder: Path, text: str) -> Settings:
    path = folder / "bench.toml"
    path.write_text(text)
    return load_settings(path)


def test_reads_every_setting_and_finds_skills_next_to_the_file(tmp_path: Path) -> None:
    assert load(tmp_path, GOOD) == Settings(
        skills=(tmp_path.resolve() / "one", tmp_path.resolve() / "two"),
        model=Model(
            address="https://api.example.com/anthropic",
            name="some-model",
            key_variable="SOME_API_KEY",
            key_header="x-api-key",
            prices=Prices(input=0.30, cache_write=0, cache_read=0.006, output=1.20),
        ),
        limits=Limits(total_usd=5, review_usd=0.5, review_minutes=15),
        runs=5,
        task="refunds",
    )


@pytest.mark.parametrize("part", ["problems", "briefs"])
def test_a_part_of_a_task_can_be_chosen_by_name(tmp_path: Path, part: str) -> None:
    assert load(tmp_path, f'{part} = ["one", "two"]\n{GOOD}').problems == ("one", "two")
    assert load(tmp_path, GOOD).problems == ()


def test_the_key_can_be_sent_as_a_bearer_token(tmp_path: Path) -> None:
    text = GOOD.replace('key = "SOME_API_KEY"', 'key = "SOME_API_KEY"\nsend_key_as = "bearer"')
    assert load(tmp_path, text).model.key_header == "bearer"


def test_how_much_the_model_thinks_can_be_set_or_left_alone(tmp_path: Path) -> None:
    text = GOOD.replace("[prices]", 'thinking = "low"\n[prices]')

    assert load(tmp_path, text).model.thinking == "low"
    assert load(tmp_path, GOOD).model.thinking is None


@pytest.mark.parametrize(
    "address",
    ["http://localhost:11434", "http://127.0.0.1:8000/v", "http://host.docker.internal:9"],
)
def test_a_model_on_this_computer_may_use_plain_http(tmp_path: Path, address: str) -> None:
    assert load(tmp_path, LOCAL.replace("http://localhost:8080", address)).model.address == address


def test_a_model_on_this_computer_needs_no_key_no_prices_and_no_limit_in_dollars(
    tmp_path: Path,
) -> None:
    settings = load(tmp_path, LOCAL)

    assert settings.model.is_local
    assert settings.model.is_free
    assert settings.model.key_variable == ""
    assert settings.model.context == 65536
    assert settings.limits.review_minutes == 60


def test_a_local_address_that_passes_calls_on_to_a_paid_provider_keeps_its_key_and_prices(
    tmp_path: Path,
) -> None:
    model = load(
        tmp_path, GOOD.replace("https://api.example.com/anthropic", "http://localhost:4000")
    ).model

    assert model.context is None
    assert model.key_variable == "SOME_API_KEY"
    assert model.prices.output == 1.20
    assert not model.is_free


def test_a_provider_may_have_a_context_but_needs_none(tmp_path: Path) -> None:
    text = GOOD.replace("[prices]", "context = 200000\n[prices]")

    assert load(tmp_path, text).model.context == 200_000
    assert load(tmp_path, GOOD).model.context is None


@pytest.mark.parametrize(
    ("before", "after", "says"),
    [
        ("context = 65536\n", "", "model.context is missing"),
        ("65536", "32768", "at least 64,000"),
        ("65536", '"64k"', "whole number"),
        ("65536", "true", "whole number"),
        (":8080", ":8080/v1", "without /v1"),
        # Once it has prices, it costs money, so it needs limits.
        ("[limits]", PRICED, "limits.total is missing"),
        # Half a price list would count some of the cost as nothing.
        ("[limits]", "[prices]\ninput = 1\n[limits]", "prices.cache_write is missing"),
    ],
)
def test_says_what_is_wrong_with_the_settings_of_a_model_on_this_computer(
    tmp_path: Path, before: str, after: str, says: str
) -> None:
    assert before in LOCAL
    with pytest.raises(UserError) as error:
        load(tmp_path, LOCAL.replace(before, after))

    assert says in str(error.value)


def test_a_provider_still_needs_a_key_and_prices(tmp_path: Path) -> None:
    with pytest.raises(UserError, match=r"model\.key is missing"):
        load(tmp_path, GOOD.replace('key = "SOME_API_KEY"\n', ""))
    with pytest.raises(UserError, match="prices is missing"):
        load(tmp_path, GOOD[: GOOD.index("[prices]")] + GOOD[GOOD.index("[limits]") :])


@pytest.mark.parametrize(
    ("old", "new", "says"),
    [
        ("runs = 5", "runs = 5\nrnus = 6", "'rnus'"),
        ("output = 1.20", "output = 1.20\noutptu = 1", "'outptu'"),
        ("runs = 5", "", "runs is missing"),
        ("minutes = 15", "", "limits.minutes is missing"),
        ("runs = 5", "runs = 0", "runs"),
        ("runs = 5", "runs = true", "runs"),
        ("runs = 5", "runs = 2.5", "runs"),
        ("input = 0.30", "input = -1", "prices.input"),
        ("input = 0.30", "input = true", "prices.input"),
        ("input = 0.30", "input = nan", "prices.input"),
        ("output = 1.20", "output = inf", "prices.output"),
        ("output = 1.20", 'output = "1.20"', "prices.output"),
        ("total = 5.00", "total = 0", "limits.total"),
        ("per_review = 0.50", "per_review = 0", "limits.per_review"),
        ("minutes = 15", "minutes = -1", "limits.minutes"),
        ('["one", "two"]', '["one"]', "exactly two"),
        ('["one", "two"]', '["one", "two", "three"]', "exactly two"),
        ('["one", "two"]', '["one", "./one"]', "twice"),
        ('name = "some-model"', 'name = ""', "model.name"),
        ("https://api.example.com/anthropic", "http://api.example.com", "https://"),
        ("https://api.example.com/anthropic", "http://localhost.example.com", "https://"),
        ("https://api.example.com/anthropic", "ftp://localhost", "https://"),
        ("https://api.example.com/anthropic", "https://me:pw@api.example.com", "password"),
        ('key = "SOME_API_KEY"', 'key = "SOME_API_KEY"\nsend_key_as = "query"', "send_key_as"),
        ("[prices]", 'thinking = "little"\n[prices]', "low, medium, high, xhigh, max"),
        ("[prices]", "thinking = 1\n[prices]", "model.thinking"),
        ("runs = 5", "runs = ", "not valid TOML"),
        ("runs = 5", 'runs = 5\nbriefs = "bakery"', "briefs must be a list"),
        ("runs = 5", 'runs = 5\nbriefs = ["a", "a"]', "briefs names the same brief twice"),
        ("runs = 5", 'runs = 5\nbriefs = ["a"]\nproblems = ["b"]', "not both"),
    ],
)
def test_a_bad_setting_is_refused_by_name(tmp_path: Path, old: str, new: str, says: str) -> None:
    assert old in GOOD

    with pytest.raises(UserError) as error:
        load(tmp_path, GOOD.replace(old, new))

    assert says in str(error.value)


@pytest.mark.parametrize(
    "pasted", ["sk-1a2b3c4d5e6f", "some_api_key", "SOME-KEY", "9KEY", "KEY\\n"]
)
def test_a_pasted_key_is_refused_and_never_repeated(tmp_path: Path, pasted: str) -> None:
    with pytest.raises(UserError) as error:
        load(tmp_path, GOOD.replace("SOME_API_KEY", pasted))

    assert "pasted" in str(error.value)
    assert pasted not in str(error.value)


def test_a_missing_file_is_named(tmp_path: Path) -> None:
    with pytest.raises(UserError, match=r"nowhere\.toml"):
        load_settings(tmp_path / "nowhere.toml")


@pytest.mark.parametrize("name", ["deepseek.toml", "local.toml"])
def test_the_examples_load_and_point_at_the_example_skills(name: str) -> None:
    path = Path(__file__).parent.parent / "examples" / name

    settings = load_settings(path)

    assert [folder.name for folder in settings.skills] == ["careful-review", "quick-review"]
    assert all((folder / "SKILL.md").is_file() for folder in settings.skills)
    assert settings.model.key_variable == tomllib.loads(path.read_text())["model"].get("key", "")
    assert settings.model.is_free is (name == "local.toml")
