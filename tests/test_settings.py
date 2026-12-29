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
    text = GOOD.replace("https://api.example.com/anthropic", address)
    assert load(tmp_path, text).model.address == address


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


def test_the_example_loads_and_points_at_the_example_skills() -> None:
    path = Path(__file__).parent.parent / "examples" / "deepseek.toml"

    settings = load_settings(path)

    assert [folder.name for folder in settings.skills] == ["careful-review", "quick-review"]
    assert all((folder / "SKILL.md").is_file() for folder in settings.skills)
    assert settings.model.key_variable == tomllib.loads(path.read_text())["model"]["key"]
