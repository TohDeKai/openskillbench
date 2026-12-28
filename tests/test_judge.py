import json
import secrets
import subprocess
from collections.abc import Iterator
from pathlib import Path

import problem_files
import pytest

from openskillsbench.model import Check, Judgement, Problem, Result
from openskillsbench.problems import judge


@pytest.fixture
def run_id() -> Iterator[str]:
    """A name of its own, so that tests side by side do not see each other's containers."""
    name = f"judge-test-{secrets.token_hex(4)}"
    yield name
    label = f"label=openskillsbench.run={name}"
    assert not subprocess.check_output(["docker", "ps", "--all", "--quiet", "--filter", label])


def sums(*hidden: Check) -> Problem:
    samples = (Check("3\n1 2 3\n", "6\n"),)
    return Problem("sum", "Sum", "Add.", "", "", samples, hidden or (Check("2\n40 2\n", "42"),))


LARGEST = Problem(
    "largest",
    "Largest",
    "Find it.",
    problem_files.STARTER,
    "largest",
    (Check("[3, 9, 9]", "[9, 2]"),),
    (Check("[5]", "[5, 1]"),),
)


@pytest.mark.parametrize(
    ("output", "wanted", "right"),
    [
        ("6\n", "6", True),
        ("1 2\n3\n\n", "1 2 3", True),
        ("6.0", "6", False),
        ("yes", "Yes", False),
        ("", "6", False),
    ],
)
def test_printed_answers_are_compared_word_by_word(output: str, wanted: str, right: bool) -> None:
    assert judge.is_right(sums(), output, wanted) is right


@pytest.mark.parametrize(
    ("output", "wanted", "right"),
    [
        ("[9, 2]", "[9,2]", True),
        ('"a b"', '"a  b"', False),
        ("[2, 9]", "[9, 2]", False),
        ("not json", "[9, 2]", False),
        ("[" * 200_000, "[9, 2]", False),
        ("9" * 5000, "9", False),
    ],
)
def test_returned_answers_are_compared_as_values(output: str, wanted: str, right: bool) -> None:
    assert judge.is_right(LARGEST, output, wanted) is right


def test_no_program_is_not_solved_and_needs_no_container() -> None:
    for program in (None, "", "  \n"):
        assert judge.judge(sums(), program, "none").result is Result.MISSING


@pytest.mark.docker
@pytest.mark.parametrize(
    ("program", "result", "passed", "detail"),
    [
        (problem_files.SOLVES_SUM, Result.SOLVED, 2, ""),
        ("print(6)", Result.WRONG, 1, ""),
        ("input(); print(sum(map(int, input().split()))); 1 / 0", Result.CRASHED, 0, "ZeroDiv"),
        ("import sys; sys.exit('no idea')", Result.CRASHED, 0, "no idea"),
        ("while True: print('x' * 10**6)", Result.CRASHED, 0, "File too large"),
        ("import os, signal; os.kill(os.getppid(), signal.SIGKILL)", Result.CRASHED, 0, "stopped"),
    ],
)
def test_a_program_is_judged_by_what_it_prints(
    program: str, result: Result, passed: int, detail: str, run_id: str
) -> None:
    found = judge.judge(sums(), program, run_id)

    assert (found.result, found.passed, found.tests) == (result, passed, 2)
    assert detail in found.detail


@pytest.mark.docker
def test_a_program_that_is_too_slow_is_stopped(
    monkeypatch: pytest.MonkeyPatch, run_id: str
) -> None:
    monkeypatch.setattr(judge, "ALLOWED_SECONDS", 1.0)

    found = judge.judge(sums(), "import os\nif os.fork(): input()\nwhile True: pass", run_id)

    assert found == Judgement(Result.SLOW, 0, 2, found.slowest, "")
    assert 1 <= found.slowest < 5


@pytest.mark.docker
@pytest.mark.parametrize(
    ("program", "result"),
    [
        (problem_files.SOLVES_LARGEST, Result.SOLVED),
        (problem_files.SOLVES_LARGEST.replace("max(nums), ", "min(nums), "), Result.WRONG),
        (problem_files.SOLVES_LARGEST.replace("largest", "biggest"), Result.CRASHED),
        ("from typing import List\n" + problem_files.STARTER + "pass", Result.WRONG),
    ],
)
def test_a_method_is_judged_by_what_it_returns(program: str, result: Result, run_id: str) -> None:
    assert judge.judge(LARGEST, program, run_id).result is result


@pytest.mark.docker
def test_the_right_answers_and_the_network_are_out_of_reach(run_id: str) -> None:
    secret = "the-hidden-answer"
    look = f"""
import os, pathlib, socket, sys
found = []
for path in [*pathlib.Path("/judge").rglob("*"), *pathlib.Path("/tmp").rglob("*")]:
    if path.is_file() and os.access(path, os.R_OK):
        if {secret[:10]!r} + {secret[10:]!r} in path.read_text(errors="replace"):
            found.append(str(path))
try:
    socket.create_connection(("1.1.1.1", 443), 2)
    found.append("the network")
except OSError:
    pass
sys.exit("found: " + repr(found))
"""

    found = judge.judge(sums(Check("1\n1\n", secret)), look, run_id)

    assert found.detail == "found: []"


@pytest.mark.docker
def test_a_saved_verdict_is_used_until_the_judge_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, run_id: str
) -> None:
    (tmp_path / "solution.txt").write_text(problem_files.SOLVES_SUM)
    first = judge.verdict(sums(), tmp_path, run_id)
    assert first.result is Result.SOLVED
    file = tmp_path / "verdict.json"
    data = json.loads(file.read_text())
    file.write_text(json.dumps({**data, "result": "wrong answer"}))

    assert judge.verdict(sums(), tmp_path, run_id).result is Result.WRONG
    monkeypatch.setattr(judge, "JUDGE", "another judge")
    assert judge.verdict(sums(), tmp_path, run_id).result is Result.SOLVED
