import json
from http.client import HTTPConnection
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pytest

from openskillsbench.model import Model, Place, Planted, Prices, Task
from openskillsbench.standin import stand_in

PRICES = Prices(input=1, cache_write=1, cache_read=1, output=1)
BUGS = tuple(Planted(f"b{n}", f"Bug {n}", "why", (Place("a.py", n, n),)) for n in range(1, 7))
TASK = Task("t", "T", Path(), "Review.", BUGS, (), "t")
LISTING = "The following skills are available for use with the Skill tool:\n\n"


def ask(model: Model, key: str, session: str, results: int, skills: str) -> dict[str, Any]:
    done = [{"type": "tool_result", "tool_use_id": "t", "content": "ok"}] * results
    text = {"type": "text", "text": f"{LISTING}{skills}- dataviz: Charts.\n"}
    body = {
        "model": model.name,
        "max_tokens": 10,
        "metadata": {"user_id": session},
        "messages": [{"role": "user", "content": [text, *done]}],
    }
    connection = HTTPConnection("127.0.0.1", urlsplit(model.address).port, timeout=10)
    connection.request("POST", "/v1/messages", json.dumps(body), {"x-api-key": key})
    reply = connection.getresponse()
    return {"status": reply.status, **json.loads(reply.read())}


def review(model: Model, key: str, session: str, skill: str = "") -> tuple[list[str], str, int]:
    skills = f"- {skill}: Finds bugs.\n" if skill else ""
    tools: list[str] = []
    findings, tokens = "", 0
    while True:
        reply = ask(model, key, session, len(tools), skills)
        tokens += sum(reply["usage"].values())
        [block] = reply["content"]
        if block["type"] == "text":
            return tools, findings, tokens
        tools.append(block["name"])
        findings = block["input"].get("content", findings)


def comparison(seed: int) -> list[tuple[list[str], str, int]]:
    with stand_in(TASK, PRICES, seed) as (model, key):
        return [review(model, key, f"session {n}", "my-skill" if n % 2 else "") for n in range(24)]


def test_a_comparison_repeats_for_a_seed_while_its_runs_differ() -> None:
    first = comparison(seed=3)

    assert first == comparison(seed=3)
    assert first != comparison(seed=4)
    assert len({findings for _, findings, _ in first}) > 6


def test_a_skill_is_usually_loaded_and_costs_more_tokens() -> None:
    runs = comparison(seed=3)
    without, with_skill = runs[::2], runs[1::2]

    assert all(tools == ["Bash", "Write"] for tools, _, _ in without)
    loaded = [tools == ["Skill", "Bash", "Write"] for tools, _, _ in with_skill]
    assert len(loaded) / 2 < sum(loaded) < len(loaded)
    assert sum(tokens for *_, tokens in with_skill) > sum(tokens for *_, tokens in without)


def test_two_reviews_at_the_same_time_do_not_mix() -> None:
    with stand_in(TASK, PRICES) as (model, key):
        one_by_one = [review(model, key, "a"), review(model, key, "b")]
    with stand_in(TASK, PRICES) as (model, key):
        for step in range(3):
            replies = [ask(model, key, session, step, "") for session in "ab"]
            if step == 1:
                written = [reply["content"][0]["input"]["content"] for reply in replies]

    assert written == [findings for _, findings, _ in one_by_one]
    assert written[0] != written[1]


@pytest.mark.parametrize("skill", ["code-review", "my-skill"])
def test_a_skill_named_like_a_built_in_one_is_still_the_users(skill: str) -> None:
    with stand_in(TASK, PRICES) as (model, key):
        used = [review(model, key, f"session {n}", skill)[0] for n in range(8)]
    assert ["Skill", "Bash", "Write"] in used


def test_any_other_key_is_refused() -> None:
    with stand_in(TASK, PRICES) as (model, key):
        assert ask(model, "wrong", "s", 0, "")["status"] == 401
        assert ask(model, key, "s", 0, "")["status"] == 200
