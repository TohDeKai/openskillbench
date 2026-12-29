"""Decides if a program solves a problem, by running it on hidden tests in a sealed container.

Only the inputs go into the container. The answers are compared out here, so a program cannot
find them.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import subprocess
from contextlib import suppress
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Timer
from typing import Any

from openskillsbench.docker import attach, docker, pack, pipe, remove_labelled
from openskillsbench.model import Check, Judgement, Problem, ProblemSet, Result, UserError
from openskillsbench.runs import SavedReview, write_file
from openskillsbench.sandbox import HARDENING, REVIEW_LABEL, RUN_LABEL, ensure_image

HERE = Path(__file__).parent
SCRIPTS = ("run_tests.py", "call.py")
# The task says 6 seconds. The rest is slack, so that a busy computer does not fail a program.
ALLOWED_SECONDS = 10.0
SECONDS_AROUND_A_TEST = 5.0
START_SECONDS = 60.0
MAX_REPORT_BYTES = 100 * 1024 * 1024
MAX_DETAIL = 200
JUDGE = hashlib.sha256(
    b"".join((HERE / name).read_bytes() for name in (Path(__file__).name, *SCRIPTS))
).hexdigest()
_ENDED = {"too slow": Result.SLOW, "crashed": Result.CRASHED}


def verdict(problem: Problem, attempt: Path, run_id: str, key: str | None = None) -> Judgement:
    """Judge the program saved in this folder, or give the verdict that this judge gave before."""
    file = attempt / "verdict.json"
    if file.exists() and (saved := _saved(file)):
        return saved
    program = attempt / "solution.txt"
    text = program.read_text("utf-8") if program.exists() else None
    judgement = judge(problem, text, run_id)
    data = json.dumps({"judge": JUDGE, **asdict(judgement)}, indent=2) + "\n"
    write_file(file, data.encode("utf-8", "replace"), key)
    return judgement


def judge_saved(
    task: ProblemSet, saved: SavedReview, run_id: str, key: str | None = None
) -> Judgement:
    problem = next(problem for problem in task.problems if problem.id == saved.planned.problem)
    return verdict(problem, saved.folder, run_id, key)


def _saved(file: Path) -> Judgement | None:
    try:
        data = json.loads(file.read_bytes())
        if data.pop("judge") != JUDGE:
            return None
        return Judgement(**{**data, "result": Result(data["result"])})
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


def judge(problem: Problem, program: str | None, run_id: str) -> Judgement:
    tests = (*problem.samples, *problem.hidden)
    if program is None or not program.strip():
        return Judgement(Result.MISSING, 0, len(tests), 0.0, "")
    name = f"openskillsbench-{run_id}-judge-{secrets.token_hex(4)}"
    try:
        docker(
            *("create", "--name", name, *HARDENING, "--network", "none", "--log-driver", "none"),
            *("--label", f"{RUN_LABEL}={run_id}", "--label", f"{REVIEW_LABEL}={name}"),
            *(ensure_image(), "python3", "-I", "/judge/run_tests.py"),
            goal="create the judge",
        )
        files = _pack(problem, tests, program)
        docker("cp", "-", f"{name}:/", stdin=files, goal="copy in the program to judge")
        return _follow(name, problem, tests)
    finally:
        with suppress(UserError):
            remove_labelled(f"{REVIEW_LABEL}={name}")


def _pack(problem: Problem, tests: tuple[Check, ...], program: str) -> bytes:
    settings = {"function": problem.function, "tests": len(tests), "seconds": ALLOWED_SECONDS}
    with TemporaryDirectory(prefix="openskillsbench-") as parent:
        folder = Path(parent)
        (folder / "inputs").mkdir()
        for number, test in enumerate(tests, start=1):
            (folder / "inputs" / str(number)).write_text(test.given, "utf-8")
        for script in SCRIPTS:
            (folder / script).write_bytes((HERE / script).read_bytes())
        (folder / "settings.json").write_text(json.dumps(settings))
        (folder / "solution.py").write_text(program, "utf-8", "replace")
        return pack(folder, "judge")


def _follow(container: str, problem: Problem, tests: tuple[Check, ...]) -> Judgement:
    slowest = 0.0
    limit = START_SECONDS + len(tests) * (ALLOWED_SECONDS + SECONDS_AROUND_A_TEST)
    with attach("start", "--attach", container, stderr=subprocess.DEVNULL) as process:
        alarm = Timer(limit, process.kill)
        alarm.start()
        try:
            for passed, test in enumerate(tests):
                report = _report(pipe(process.stdout).readline(MAX_REPORT_BYTES))
                if report is None:
                    return Judgement(
                        Result.CRASHED, passed, len(tests), slowest, _why_it_ended(container)
                    )
                slowest = max(slowest, report["seconds"])
                result = _result(problem, test, report)
                if result is not Result.SOLVED:
                    detail = report["detail"][:MAX_DETAIL]
                    return Judgement(result, passed, len(tests), slowest, detail)
            return Judgement(Result.SOLVED, len(tests), len(tests), slowest, "")
        finally:
            alarm.cancel()
            process.kill()


def _result(problem: Problem, test: Check, report: dict[str, Any]) -> Result:
    if report["ended"] in _ENDED:
        return _ENDED[report["ended"]]
    return Result.SOLVED if is_right(problem, report["output"], test.wanted) else Result.WRONG


def _report(line: bytes) -> dict[str, Any] | None:
    """A program could write lines of its own here, so take only what looks like a report."""
    try:
        data = json.loads(line)
        kinds = {"ended": str, "seconds": float, "output": str, "detail": str}
        good = all(isinstance(data[name], kind) for name, kind in kinds.items())
    except (ValueError, KeyError, TypeError, RecursionError):
        return None
    return data if good else None


def _why_it_ended(container: str) -> str:
    # This raises when Docker itself is gone, so that a program is not blamed for that.
    state = docker(
        "inspect", "--format", "{{.State.OOMKilled}}", container, goal="look at the judge"
    )
    return "It used too much memory." if state == "true" else "It stopped the test runner."


def is_right(problem: Problem, output: str, wanted: str) -> bool:
    if not problem.function:
        return output.split() == wanted.split()
    try:
        return bool(json.loads(output) == json.loads(wanted))
    except (ValueError, RecursionError):
        return False
