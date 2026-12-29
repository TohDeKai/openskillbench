"""Programs for the stand-in model to write, so that a trial run has some right answers.

A right one just looks its answer up. The stand-in can do that because it runs outside the
sandbox, next to the hidden tests. A real model gets neither them nor these programs.
"""

from __future__ import annotations

import hashlib
import json

from openskillsbench.model import Problem

MAX_ANSWERS = 100_000
WRONG = "print(0)\n"
WRONG_METHOD = "class Solution:\n    def {function}(self, *given):\n        return None\n"
RIGHT = """\
import hashlib
import json
import sys

ANSWERS = json.loads({answers!r})
print(ANSWERS[hashlib.sha256(sys.stdin.buffer.read()).hexdigest()])
"""
RIGHT_METHOD = """\
import hashlib
import json

ANSWERS = json.loads({answers!r})


class Solution:
    def {function}(self, *given):
        return json.loads(ANSWERS[hashlib.sha256(json.dumps(given).encode()).hexdigest()])
"""


def made_up_program(problem: Problem, solves: bool) -> str:
    tests = (*problem.samples, *problem.hidden)
    if not solves or sum(len(test.wanted) for test in tests) > MAX_ANSWERS:
        return WRONG_METHOD.format(function=problem.function) if problem.function else WRONG
    answers = json.dumps({_seen(problem, test.given): test.wanted for test in tests})
    template = RIGHT_METHOD if problem.function else RIGHT
    return template.format(answers=answers, function=problem.function)


def _seen(problem: Problem, given: str) -> str:
    if problem.function:
        given = json.dumps([json.loads(line) for line in given.split("\n") if line.strip()])
    return hashlib.sha256(given.encode()).hexdigest()
