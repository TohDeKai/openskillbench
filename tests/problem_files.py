"""A small made-up problem file in the format of the real one, so tests need no download."""

import base64
import hashlib
import json
import pickle
import zlib
from pathlib import Path
from typing import Any

from openskillsbench.model import ProblemSet
from openskillsbench.problems import read_problem_set

Tests = list[tuple[str, str]]

SUM = """\
Read N and then N numbers. Print their sum.\r
"""
LARGEST = "Given an array of integers nums, return the largest one and how often it is there."
STARTER = "class Solution:\n    def largest(self, nums: List[int]) -> List[int]:\n        "
SOLVES_SUM = "input()\nprint(sum(map(int, input().split())))\n"
SOLVES_LARGEST = """\
from typing import List


class Solution:
    def largest(self, nums: List[int]) -> List[int]:
        print("a line for debugging")
        return max(nums), nums.count(max(nums))
"""


def tests_of(kind: str, tests: Tests) -> list[dict[str, str]]:
    return [{"input": given, "output": wanted, "testtype": kind} for given, wanted in tests]


def packed(content: object) -> str:
    return base64.b64encode(zlib.compress(pickle.dumps(content))).decode()


def entry(
    name: str, text: str, public: Tests, private: Tests, starter: str = "", function: str = ""
) -> dict[str, Any]:
    kind = "functional" if function else "stdin"
    return {
        "question_title": name.title(),
        "question_content": text,
        "platform": "leetcode" if function else "atcoder",
        "question_id": name,
        "contest_id": name,
        "contest_date": "2025-01-04T00:00:00",
        "starter_code": starter,
        "difficulty": "hard",
        "public_test_cases": json.dumps(tests_of(kind, public)),
        "private_test_cases": packed(json.dumps(tests_of(kind, private))),
        "metadata": json.dumps({"func_name": function} if function else {}),
    }


def entries() -> list[dict[str, Any]]:
    return [
        entry(
            "sum", SUM, [("3\n1 2 3\n", "6\n")], [("2\n40 2\n", "42\n"), ("1\n-7777\n", "-7777")]
        ),
        entry(
            "largest",
            LARGEST,
            [("[3, 9, 9]", "[9, 2]")],
            [("[5]", "[5, 1]"), ("[-8123, -8123]", "[-8123, 2]")],
            STARTER,
            "largest",
        ),
        entry("many", "Print any number.", [("1\n", "1\n")], [("2\n", "7\n")]),
        {**entry("easy", "Print 1.", [("1\n", "1\n")], []), "difficulty": "easy"},
    ]


def make_task(folder: Path, cache: Path, rows: list[dict[str, Any]] | None = None) -> Path:
    data = "".join(json.dumps(row) + "\n" for row in rows or entries()).encode()
    digest = hashlib.sha256(data).hexdigest()
    folder.mkdir(parents=True)
    about = {
        "title": "Small problems",
        "source": {
            "name": "Test problems",
            "address": "https://example.com/problems.jsonl",
            "sha256": digest,
            "bytes": len(data),
        },
        "difficulty": "hard",
        "left_out": {"many": "It has several right answers."},
    }
    (folder / "task.json").write_text(json.dumps(about))
    cache.mkdir(parents=True, exist_ok=True)
    (cache / f"{digest[:16]}.jsonl").write_bytes(data)
    return folder


def small_set(tmp_path: Path, *chosen: str) -> ProblemSet:
    folder = tmp_path / "tasks" / "small"
    cache = tmp_path / "cache" / "openskillsbench"
    return read_problem_set(folder if folder.exists() else make_task(folder, cache), chosen)
