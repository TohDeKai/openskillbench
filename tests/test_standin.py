import json
import shutil
import subprocess
from http.client import HTTPConnection
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from bug_files import ADDS, make_task

from openskillsbench import alone, fixes
from openskillsbench.designs import prompt_for
from openskillsbench.model import Brief, BriefSet, Model, Place, Planted, Prices, Task
from openskillsbench.standin import QUESTION, stand_in

PRICES = Prices(input=1, cache_write=1, cache_read=1, output=1)
BUGS = tuple(Planted(f"b{n}", f"Bug {n}", "why", (Place("a.py", n, n),)) for n in range(1, 7))
TASK = Task("t", "T", Path(), "Review.", BUGS, (), "t")
LISTING = "The following skills are available for use with the Skill tool:\n\n"


def ask(
    model: Model, key: str, session: str, results: int, skill: str, prompt: str = ""
) -> dict[str, Any]:
    done = [{"type": "tool_result", "tool_use_id": "t", "content": "ok"}] * results
    loaded = f"Base directory for this skill: /home/node/.claude/skills/{skill}\n\nLook hard.\n"
    text = {
        "type": "text",
        "text": f"{LISTING}- dataviz: Charts.\n{loaded if skill else ''}{prompt}",
    }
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
    tools: list[str] = []
    findings, tokens, told = "", 0, ""
    while True:
        reply = ask(model, key, session, len(tools), skill, told)
        tokens += sum(reply["usage"].values())
        [block] = reply["content"]
        if block.get("text") == QUESTION:
            assert not told
            told = alone.reply("findings.json")
            continue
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


def test_a_skill_changes_the_result_and_costs_more_tokens() -> None:
    runs = comparison(seed=3)
    without, with_skill = runs[::2], runs[1::2]

    assert all(tools == ["Bash", "Write"] for tools, _, _ in runs)
    assert {findings for _, findings, _ in without} != {findings for _, findings, _ in with_skill}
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


def test_any_other_key_is_refused() -> None:
    with stand_in(TASK, PRICES) as (model, key):
        assert ask(model, "wrong", "s", 0, "")["status"] == 401
        assert ask(model, key, "s", 0, "")["status"] == 200


def test_a_page_is_made_for_the_brief_that_was_asked_for_and_looked_at() -> None:
    briefs = tuple(Brief(f"b{n}", "component", f"Thing {n}", f"- part <{n}>") for n in (1, 2))
    with stand_in(BriefSet("d", "D", briefs, "d"), PRICES) as (model, key):
        blocks = [
            ask(model, key, "s", step, "", prompt_for(briefs[1]))["content"][0] for step in range(5)
        ]

    assert [block.get("name", "ends") for block in blocks] == [
        *("Read", "Write", "Bash", "Read", "ends")
    ]
    assert "<h1>Thing 2</h1>" in blocks[1]["input"]["content"]
    assert "part &lt;2&gt;" in blocks[1]["input"]["content"]
    assert blocks[2]["input"]["command"].startswith("screenshot index.html ")


def test_a_bug_is_fixed_with_a_known_fix_that_is_right_or_wrong(tmp_path: Path) -> None:
    task = fixes.read_cases(make_task(tmp_path / "task", "wrong-sum"))
    prompt, results = fixes.prompt_for(task.problems[0]), set()
    with stand_in(task, PRICES) as (model, key):
        for n in range(12):
            steps = [ask(model, key, f"{n}", step, "", prompt) for step in range(4)]
            blocks = [step["content"][0] for step in steps]
            project = make_project(tmp_path / f"project-{n}", task.problems[0].folder)
            command = blocks[1]["input"]["command"]
            subprocess.run(["sh", "-c", command], cwd=project, check=True)
            results.add((project / "shop/sums.py").read_text())

    assert [block.get("name", "ends") for block in blocks] == ["Read", "Bash", "Bash", "ends"]
    assert results == {ADDS, ADDS.replace("a + b", "abs(a - b)")}


def make_project(folder: Path, case: Path) -> Path:
    shutil.copytree(case / "project", folder)
    subprocess.run(["git", "init", "--quiet"], cwd=folder, check=True)
    return folder


def test_it_sometimes_asks_a_question_first_but_only_with_a_skill() -> None:
    def asks(model: Model, key: str, session: str, skill: str) -> bool:
        return ask(model, key, session, 0, skill)["content"][0].get("text") == QUESTION

    with stand_in(TASK, PRICES) as (model, key):
        without = [asks(model, key, f"none {n}", "") for n in range(40)]
        with_skill = [asks(model, key, f"skill {n}", "my-skill") for n in range(40)]

    assert not any(without)
    assert 0 < sum(with_skill) < 40
