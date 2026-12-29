"""Decides if a bug is fixed, by running hidden checks on the changed project in a sealed container.

The checks call the code of the fix, so both are in the same container. The agent never sees them.
"""

from __future__ import annotations

import ast
import hashlib
import json
import secrets
import subprocess
from collections.abc import Iterator
from contextlib import suppress
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath
from threading import Timer
from typing import Any

from openskillsbench.docker import attach, docker, pack_files, pipe, remove_labelled
from openskillsbench.fixes import changes, project_of
from openskillsbench.model import Case, CaseSet, Judgement, Result, UserError
from openskillsbench.runs import CHANGES_FILE, SavedReview, write_file
from openskillsbench.sandbox import HARDENING, REVIEW_LABEL, RUN_LABEL, ensure_image

HERE = Path(__file__).parent
RUNNER = "run_checks.py"
# The project's own tests are one of the checks.
OWN_TESTS = {"tests": "The project’s own tests still pass."}
SECONDS = 25.0
SECONDS_AROUND_A_CHECK = 5.0
START_SECONDS = 60.0
MAX_REPORT_BYTES = 64 * 1024


@dataclass(frozen=True, slots=True)
class _Report:
    name: str
    passed: bool
    seconds: float


def checks_of(case: Case) -> dict[str, str]:
    """The names of the hidden checks, with what each one makes sure of."""
    module = ast.parse((case.folder / "checks.py").read_text("utf-8"))
    found = {
        f"{group.name}.{check.name}": (ast.get_docstring(check) or check.name).splitlines()[0]
        for group in module.body
        if isinstance(group, ast.ClassDef)
        for check in group.body
        if isinstance(check, ast.FunctionDef) and check.name.startswith("test_")
    }
    return found | OWN_TESTS


def judge_saved(
    task: CaseSet, saved: SavedReview, run_id: str, key: str | None = None
) -> Judgement:
    case = next(case for case in task.problems if case.id == saved.planned.problem)
    return verdict(case, saved.folder, run_id, key)


def verdict(case: Case, attempt: Path, run_id: str, key: str | None = None) -> Judgement:
    """Judge the fix saved in this folder, or give the verdict that these checks gave before."""
    file, mark = attempt / "verdict.json", judge_mark(case)
    if file.exists() and (saved := _saved(file, mark)):
        return saved
    judgement = judge(case, read_changes(attempt), run_id)
    data = json.dumps({"judge": mark, **asdict(judgement)}, indent=2) + "\n"
    write_file(file, data.encode(), key)
    return judgement


def read_changes(attempt: Path) -> changes.Changes:
    """What the agent changed in this try. It is empty if the agent changed nothing."""
    file = attempt / CHANGES_FILE
    try:
        return changes.from_text(file.read_text("utf-8")) if file.exists() else {}
    except ValueError as error:
        raise UserError(f"{file} is damaged: {error}.") from error


def judge_mark(case: Case) -> str:
    """Another judge or other checks can come to another verdict."""
    files = (Path(__file__), HERE / RUNNER, case.folder / "checks.py")
    return hashlib.sha256(b"".join(file.read_bytes() for file in files)).hexdigest()


def _saved(file: Path, mark: str) -> Judgement | None:
    try:
        data = json.loads(file.read_bytes())
        if data.pop("judge") != mark:
            return None
        return Judgement(**{**data, "result": Result(data["result"])})
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


def judge(case: Case, changed: changes.Changes, run_id: str) -> Judgement:
    checks = checks_of(case)
    if not changed:
        return Judgement(Result.UNCHANGED, 0, len(checks), 0.0, "")
    name = f"openskillsbench-{run_id}-judge-{secrets.token_hex(4)}"
    try:
        docker(
            *("create", "--name", name, *HARDENING, "--network", "none", "--log-driver", "none"),
            *("--label", f"{RUN_LABEL}={run_id}", "--label", f"{REVIEW_LABEL}={name}"),
            *(ensure_image(), "python3", "-I", f"/judge/{RUNNER}"),
            goal="create the judge",
        )
        files = pack_files(_files(case, changed, list(checks)))
        docker("cp", "-", f"{name}:/", stdin=files, goal="copy in the fix to judge")
        reports = {report.name: report for report in _reports(name, len(checks))}
        # This raises when Docker itself is gone, so that a fix is not blamed for that.
        docker("inspect", "--format", "{{.State.Status}}", name, goal="look at the judge")
    finally:
        with suppress(UserError):
            remove_labelled(f"{REVIEW_LABEL}={name}")
    return _judgement(checks, reports)


def _files(case: Case, changed: changes.Changes, names: list[str]) -> dict[str, bytes]:
    """The tests of the project go in as they were, because the agent may have changed them."""
    own = {it: text for it, text in changed.items() if PurePosixPath(it).parts[0] != "tests"}
    project = changes.apply(project_of(case), own)
    return {
        "judge/settings.json": json.dumps({"checks": names, "seconds": SECONDS}).encode(),
        f"judge/{RUNNER}": (HERE / RUNNER).read_bytes(),
        "judge/checks.py": (case.folder / "checks.py").read_bytes(),
        **{f"judge/project/{name}": data for name, data in project.items()},
    }


def _reports(container: str, count: int) -> Iterator[_Report]:
    limit = START_SECONDS + count * (SECONDS + SECONDS_AROUND_A_CHECK)
    with attach("start", "--attach", container, stderr=subprocess.DEVNULL) as process:
        alarm = Timer(limit, process.kill)
        alarm.start()
        try:
            while line := pipe(process.stdout).readline(MAX_REPORT_BYTES):
                # A line that is no report can only come from the fix. Its check then has none.
                with suppress(ValueError, KeyError, TypeError):
                    yield _report(json.loads(line))
        finally:
            alarm.cancel()
            process.kill()


def _report(line: Any) -> _Report:
    return _Report(str(line["name"]), line["ended"] == "passed", float(line["seconds"]))


def _judgement(checks: dict[str, str], reports: dict[str, _Report]) -> Judgement:
    """A check without a report counts as failed: the fix stopped everything."""
    passed = {name for name, report in reports.items() if report.passed}
    failed = [says for name, says in checks.items() if name not in passed]
    return Judgement(
        result=Result.NOT_FIXED if failed else Result.FIXED,
        passed=len(checks) - len(failed),
        tests=len(checks),
        slowest=max((report.seconds for report in reports.values()), default=0.0),
        detail="\n".join(failed),
    )
