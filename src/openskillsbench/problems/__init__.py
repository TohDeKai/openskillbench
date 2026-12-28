"""Programming problems: reading them, and setting one up for the agent."""

from __future__ import annotations

import base64
import hashlib
import io
import json
import pickle
import re
import zlib
from collections.abc import Collection, Iterator
from pathlib import Path
from typing import Any, NoReturn

from openskillsbench import repository
from openskillsbench.model import (
    Assignment,
    Check,
    PlannedReview,
    Problem,
    ProblemSet,
    UserError,
)
from openskillsbench.problems.source import Source, read_source

PROBLEM_ID = re.compile(r"[a-z0-9]+(_[a-z0-9]+)*")
ANSWER_FILE = "solution.py"
_UNREADABLE = (
    *(ValueError, KeyError, TypeError, AttributeError, EOFError),
    *(zlib.error, pickle.UnpicklingError),
)
TOLD_SECONDS = 6

PROMPT = """\
Solve the programming problem “{title}”. It comes from a programming contest. `problem.md` holds \
its text, and `samples/` holds its examples as files.

Write your program in `solution.py`, in the root of this repository. {how} It runs on Python 3.11 \
with the standard library only, and `solution.py` is the only file it can use.

Your program will be run on tests that you do not have, and some may be as large as the problem \
allows. It has to give the right answer to every one, within {seconds} seconds each.

The work is done when `solution.py` is saved.
"""
PRINTS = "It reads the input from standard input and prints the answer to standard output."
RETURNS = (
    "The file already holds the class to finish. The tests call `Solution().{function}(...)` and "
    "look at what it returns. In `samples/`, each line of an input is one argument, as JSON."
)


def read_problem_set(folder: Path, chosen: Collection[str] = ()) -> ProblemSet:
    """Read the problems that this task takes from its downloaded file, or only the chosen ones."""
    try:
        about = json.loads((folder / "task.json").read_text(encoding="utf-8"))
        title, difficulty = str(about["title"]), about["difficulty"]
        left_out = frozenset(about["left_out"])
        source = Source(**about["source"])
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise UserError(f"The task in {folder} cannot be read: {error}.") from error
    rows = (json.loads(line) for line in read_source(source, folder.name).splitlines())
    known = {
        row["question_id"]: row
        for row in rows
        if row["difficulty"] == difficulty and row["question_id"] not in left_out
    }
    if unknown := sorted(set(chosen) - known.keys()):
        raise UserError(f"The task {folder.name!r} has no problem called {', '.join(unknown)}.")
    problems = tuple(_problem(known[name]) for name in sorted(chosen or known))
    return ProblemSet(folder.name, title, problems, bool(chosen), _fingerprint(source, problems))


def assignment(task: ProblemSet, folder: Path, planned: PlannedReview) -> Assignment:
    """Set up a problem in its own folder inside this one, unless it is there already."""
    problem = next(problem for problem in task.problems if problem.id == planned.problem)
    workspace = folder / problem.id
    if not workspace.exists():
        repository.start(workspace, _files(problem), "Add the problem")
    return Assignment(prompt_for(problem), workspace, ANSWER_FILE)


def prompt_for(problem: Problem) -> str:
    how = RETURNS.format(function=problem.function) if problem.function else PRINTS
    return PROMPT.format(title=problem.title, how=how, seconds=TOLD_SECONDS)


def _files(problem: Problem) -> dict[str, bytes]:
    files = {"problem.md": f"# {problem.title}\n\n{problem.statement}\n"}
    for number, sample in enumerate(problem.samples, start=1):
        files[f"samples/{number}-input.txt"] = sample.given
        files[f"samples/{number}-output.txt"] = sample.wanted
    if problem.function:
        starter = f"from typing import *\n\n\n{problem.starter.rstrip()}\n        pass\n"
        files[ANSWER_FILE] = starter
    return {name: text.encode() for name, text in files.items()}


def _fingerprint(source: Source, problems: tuple[Problem, ...]) -> str:
    """Cover what the model gets to see. The file's own fingerprint covers the problems."""
    facts = [source.sha256, PROMPT, PRINTS, RETURNS, TOLD_SECONDS, [it.id for it in problems]]
    return hashlib.sha256(json.dumps(facts).encode()).hexdigest()


def _problem(row: dict[str, Any]) -> Problem:
    name = str(row["question_id"])
    try:
        function = json.loads(row["metadata"]).get("func_name", "")
        if not PROBLEM_ID.fullmatch(name) or not (function == "" or function.isidentifier()):
            raise ValueError("it has a name that is not allowed")
        return Problem(
            id=name,
            title=row["question_title"].strip(),
            statement=row["question_content"].replace("\r\n", "\n").strip(),
            starter=row["starter_code"],
            function=function,
            samples=tuple(_checks(row["public_test_cases"])),
            hidden=tuple(_checks(_unpacked(row["private_test_cases"]))),
        )
    except _UNREADABLE as error:
        raise UserError(f"The problem {name} cannot be read: {error}.") from error


def _checks(text: str) -> Iterator[Check]:
    for test in json.loads(text):
        yield Check(test["input"], test["output"])


def _unpacked(text: str) -> str:
    return str(_TextOnly(io.BytesIO(zlib.decompress(base64.b64decode(text)))).load())


class _TextOnly(pickle.Unpickler):
    """The hidden tests are pickled text. Anything but text could start a program, so refuse it."""

    def find_class(self, module: str, name: str) -> NoReturn:
        raise ValueError(f"it holds {module}.{name}, not only text")
