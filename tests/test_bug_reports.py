"""What must hold for every bug report: the bug is real, and only a real fix passes the checks."""

import re
import secrets
import subprocess
import sys
from pathlib import Path

import pytest
from bug_cases import CASES, build, case_ids, fixes, what_changed

from openskillsbench import repository
from openskillsbench.fixes import judge, project_of, prompt_for
from openskillsbench.model import Case, CaseSet, Result
from openskillsbench.tasks import load_task

GIVEAWAYS = (
    r"\b(bugs?|planted|todo|fixme|hack|benchmark|openskillsbench|skills?|race|deadlock|idempot\w*"
    r"|toctou|idor)\b"
)

every_case = pytest.mark.parametrize("case", case_ids())


def find(case: str) -> Case:
    task = load_task("bug-reports", (case,))
    assert isinstance(task, CaseSet)
    return task.problems[0]


def known(kind: str) -> list[tuple[str, str]]:
    return [(case, fix) for case in case_ids() for fix in fixes(case, kind)]


def test_there_are_two_bugs_of_each_kind() -> None:
    task = load_task("bug-reports")

    assert isinstance(task, CaseSet)
    assert [case.id for case in task.problems] and {it.id for it in task.problems} == set(
        case_ids()
    )
    groups = [case.group for case in task.problems]
    assert {group: groups.count(group) for group in groups} == {
        "Timing": 2,
        "Several systems": 2,
        "State": 2,
        "Environment": 2,
        "Logic": 2,
        "Security": 2,
    }


@every_case
def test_the_projects_own_tests_do_not_show_the_bug(case: str, tmp_path: Path) -> None:
    project = build(case, "", tmp_path / "project")

    done = subprocess.run([sys.executable, "-m", "unittest"], cwd=project, capture_output=True)

    assert done.returncode == 0, done.stderr.decode()


@every_case
def test_nothing_the_agent_sees_gives_the_cause_away(case: str) -> None:
    about, files = find(case), project_of(find(case))
    seen = prompt_for(about) + "".join(f"{name}\n{data.decode()}" for name, data in files.items())

    assert {"README.md", "report.md"} < files.keys()
    assert about.cause not in seen
    assert not re.search(GIVEAWAYS, seen, re.I)
    assert not any("check" in name or "patch" in name for name in files)


@every_case
def test_every_check_says_what_it_makes_sure_of(case: str) -> None:
    checks = judge.checks_of(find(case))

    assert len(checks) >= 5
    assert len(set(checks.values())) == len(checks)
    assert all(re.fullmatch(r"[A-Z0-9“].*\.", says) for says in checks.values())


@every_case
def test_every_bug_has_a_cause_and_known_fixes_of_both_kinds(case: str) -> None:
    assert len(find(case).cause) > 80
    assert "right" in fixes(case, "right")
    assert len(fixes(case, "wrong")) >= 2
    for name in (*fixes(case, "right"), *fixes(case, "wrong")):
        why, _, _ = (CASES / case / "fixes" / f"{name}.patch").read_text().partition("diff --git")
        assert why.strip(), f"{name} does not say why"


@pytest.mark.docker
@every_case
def test_the_bug_shows_when_it_is_not_fixed(case: str) -> None:
    changed = {"notes.txt": "I looked at it.\n"}

    found = judge.judge(find(case), changed, secrets.token_hex(4))

    assert found.result is Result.NOT_FIXED
    assert judge.OWN_TESTS["tests"] not in found.detail


@pytest.mark.docker
@pytest.mark.parametrize(("case", "fix"), known("right"))
def test_a_right_fix_passes_every_check(case: str, fix: str, tmp_path: Path) -> None:
    found = judge.judge(find(case), what_changed(case, fix, tmp_path / "p"), secrets.token_hex(4))

    assert (found.result, found.detail) == (Result.FIXED, "")


@pytest.mark.docker
@pytest.mark.parametrize(("case", "fix"), known("wrong"))
def test_a_fix_that_only_looks_right_is_refused(case: str, fix: str, tmp_path: Path) -> None:
    found = judge.judge(find(case), what_changed(case, fix, tmp_path / "p"), secrets.token_hex(4))

    assert found.result is Result.NOT_FIXED
    assert found.passed > 0


def test_a_known_fix_is_read_as_the_files_it_changes(tmp_path: Path) -> None:
    changed = what_changed("double-charge", "right", tmp_path / "p")
    before = repository.read_tree(CASES / "double-charge" / "project")

    assert changed
    assert all(name.endswith(".py") and name in before for name in changed)
