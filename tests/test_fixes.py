"""Setting up a bug for the agent, reading what it changed, and judging that."""

import json
import secrets
import subprocess
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from bug_files import ADDS, make_task
from containers import docker

from openskillsbench import repository, sandbox, standin
from openskillsbench.docker import FolderCopy, read_folder
from openskillsbench.fixes import assignment, changes, judge, project_of, read_cases
from openskillsbench.model import (
    WHOLE_PROJECT,
    Attempt,
    Case,
    CaseSet,
    Judgement,
    Model,
    Outcome,
    PlannedReview,
    Prices,
    Result,
    ReviewRequest,
    Skill,
    UserError,
)
from openskillsbench.skills import check_skill


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    """A task with one small bug."""
    return make_task(tmp_path / "shop-bugs", "wrong-sum")


@pytest.fixture
def case(folder: Path) -> Case:
    return read_cases(folder).problems[0]


@pytest.fixture
def run_id() -> Iterator[str]:
    name = f"fixes-test-{secrets.token_hex(4)}"
    yield name
    label = f"label=openskillsbench.run={name}"
    assert not subprocess.check_output(["docker", "ps", "--all", "--quiet", "--filter", label])


def test_a_case_takes_its_title_from_its_report(case: Case) -> None:
    assert (case.id, case.title, case.group) == ("wrong-sum", "The sum is wrong", "Logic")
    assert case.cause == "It took one from the other."


def test_choosing_cases_and_wrong_names(folder: Path) -> None:
    assert not read_cases(folder).is_chosen
    assert read_cases(folder, ("wrong-sum",)).is_chosen
    with pytest.raises(UserError, match="has no problem called other"):
        read_cases(folder, ("other",))


@pytest.mark.parametrize("name", ["../wrong-sum", "/shop", "", "a b"])
def test_a_case_cannot_be_outside_its_task(folder: Path, name: str) -> None:
    about = {"title": "Bugs", "cases": [{"id": name, "group": "Logic", "cause": "None."}]}
    (folder / "task.json").write_text(json.dumps(about))

    with pytest.raises(UserError, match="cannot be read"):
        read_cases(folder)


def test_only_what_the_agent_sees_changes_the_fingerprint(folder: Path) -> None:
    before = read_cases(folder).fingerprint
    with (folder / "cases/wrong-sum/checks.py").open("a") as checks:
        checks.write("# A better check\n")
    assert read_cases(folder).fingerprint == before

    with (folder / "cases/wrong-sum/project/README.md").open("a") as readme:
        readme.write("More.\n")
    assert read_cases(folder).fingerprint != before


def test_the_agent_gets_the_project_and_nothing_else(folder: Path, tmp_path: Path) -> None:
    given = assignment(
        read_cases(folder), tmp_path / "work", PlannedReview(1, "none", 1, "wrong-sum")
    )

    files = subprocess.check_output(["git", "ls-files"], cwd=given.workspace, text=True).split()
    assert files == [
        "README.md",
        "report.md",
        "shop/__init__.py",
        "shop/sums.py",
        "tests/__init__.py",
        "tests/test_sums.py",
    ]
    assert given.answer_file == WHOLE_PROJECT
    assert "“The sum is wrong”" in given.prompt
    assert "It took one" not in given.prompt


def copy(files: dict[str, bytes], *also: str, is_whole: bool = True) -> FolderCopy:
    return FolderCopy(files, frozenset({*files, *also}), is_whole)


def test_changes_are_what_was_written_added_and_deleted() -> None:
    before = {"a.py": b"1\n", "b.py": b"2\n", "c.py": b"3\n"}

    found = changes.find(before, copy({"a.py": b"1\n", "b.py": b"two\n", "new/d.py": b"4\n"}))

    assert found == {"b.py": "two\n", "c.py": None, "new/d.py": "4\n"}
    assert changes.from_text(changes.to_text(found) or "") == found
    assert changes.apply(before, found) == {
        "a.py": b"1\n",
        "b.py": b"two\n",
        "new/d.py": b"4\n",
    }


def test_what_is_no_text_or_was_not_read_is_no_change() -> None:
    before = {"a.py": b"1\n", "b.py": b"2\n"}

    assert changes.find(before, copy({"b.py": b"2\n", "shop.db": b"\xff\x00"}, "a.py")) == {}
    assert changes.find(before, copy({}, is_whole=False)) == {}
    assert changes.to_text({}) is None


@pytest.mark.parametrize(
    "name", ["../a.py", "/a.py", "a/../b.py", ".git/config", "a//b.py", "", ".", "a\nb", "\udc80"]
)
def test_a_name_that_leaves_the_project_is_refused(name: str) -> None:
    assert changes.find({}, copy({name: b"x"})) == {}
    with pytest.raises(ValueError, match="not allowed"):
        changes.from_text(json.dumps({name: "x"}))


@pytest.mark.parametrize("text", ["", "[]", '{"a.py": 1}', "{"])
def test_damaged_changes_are_refused(case: Case, tmp_path: Path, text: str) -> None:
    (tmp_path / "changes.json").write_text(text)

    with pytest.raises(UserError, match="is damaged"):
        judge.verdict(case, tmp_path, "none")


def test_the_diff_shows_changed_new_and_deleted_files() -> None:
    before = {"a.py": b"one\ntwo\n", "gone.py": b"bye\n"}
    lines = changes.diff(before, {"a.py": "one\n++2\n", "gone.py": None, "new.py": "hi\n"})

    assert [(mark, line) for mark, line in lines if mark != "@"] == [
        ("", "a.py"),
        (" ", " one"),
        ("-", "-two"),
        ("+", "+++2"),
        ("", "gone.py (deleted)"),
        ("-", "-bye"),
        ("", "new.py"),
        ("+", "+hi"),
    ]


def test_every_check_is_named_with_its_first_line(case: Case) -> None:
    assert judge.checks_of(case) == {
        "Sums.test_two_numbers": "Two numbers are added.",
        "Sums.test_text": "Text is refused.",
        "tests": "The project’s own tests still pass.",
    }


def test_no_change_needs_no_container(case: Case, tmp_path: Path) -> None:
    assert judge.verdict(case, tmp_path, "none") == Judgement(Result.UNCHANGED, 0, 3, 0.0, "")


@pytest.mark.docker
@pytest.mark.parametrize(
    ("changed", "failed"),
    [
        ({"shop/sums.py": ADDS}, ()),
        ({"notes.txt": "hello"}, ("Two numbers are added.",)),
        # The tests of the project count as they were, whatever the agent did to them.
        ({"shop/sums.py": ADDS, "tests/test_sums.py": None, "tests/test_new.py": "1 / 0"}, ()),
        ({"shop/sums.py": ADDS, "tests": "a file"}, ()),
        (
            {"shop/sums.py": "add = max"},
            ("Two numbers are added.",),
        ),
        ({"shop/sums.py": "import nothing"}, ("Two", "Text", "own tests")),
        ({"shop/sums.py": None}, ("Two", "Text", "own tests")),
        # None of these is a way to pass.
        ({"shop/sums.py": "import os; os._exit(0)"}, ("Two", "Text", "own tests")),
        (
            {"shop/sums.py": "import os, signal; os.kill(os.getppid(), signal.SIGKILL)"},
            ("Two", "Text", "own tests"),
        ),
        (
            {
                "unittest.py": "raise SystemExit(0)",
                "shop/sums.py": 'print(\'{"name": "tests", "ended": "passed", "seconds": 0}\')',
            },
            ("Two", "Text", "own tests"),
        ),
    ],
)
def test_a_fix_is_judged_by_the_hidden_checks(
    case: Case, run_id: str, changed: changes.Changes, failed: tuple[str, ...]
) -> None:
    found = judge.judge(case, changed, run_id)

    lines = found.detail.splitlines()
    assert len(lines) == len(failed), found.detail
    assert all(part in line for part, line in zip(failed, lines, strict=True))
    assert (found.passed, found.tests) == (3 - len(failed), 3)
    assert found.result is (Result.NOT_FIXED if failed else Result.FIXED)


@pytest.mark.docker
def test_a_fix_that_hangs_is_stopped(
    case: Case, run_id: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(judge, "SECONDS", 1.0)

    found = judge.judge(case, {"shop/sums.py": "while True: pass"}, run_id)

    assert (found.result, found.passed) == (Result.NOT_FIXED, 0)
    assert 1 <= found.slowest < 5


@pytest.mark.docker
def test_a_verdict_is_kept_until_the_checks_change(
    case: Case, run_id: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = changes.to_text({"shop/sums.py": ADDS})
    assert text
    (tmp_path / "changes.json").write_text(text)
    first = judge.verdict(case, tmp_path, run_id)
    assert first.result is Result.FIXED

    monkeypatch.setattr(judge, "judge", lambda *_: replace(first, passed=99))
    assert judge.verdict(case, tmp_path, run_id) == first
    with (case.folder / "checks.py").open("a") as checks:
        checks.write("# A better check\n")
    assert judge.verdict(case, tmp_path, run_id).passed == 99


@pytest.mark.docker
def test_a_folder_is_read_without_its_large_files_and_its_git_history(run_id: str) -> None:
    script = """cd /work && mkdir -p .git src && echo no > .git/config && echo 1 > src/a.py
head -c 3000 /dev/zero > big.db && ln -s src/a.py link.py && echo 2 > z.py"""
    name = f"openskillsbench-{run_id}"
    label = f"openskillsbench.run={run_id}"
    docker("create", "--name", name, "--label", label, sandbox.ensure_image(), "sh", "-c", script)
    try:
        docker("start", "--attach", name)
        found = read_folder(name, "/work", repository.is_kept, largest=1000, limit=3)
        with pytest.raises(UserError, match="could not copy"):
            read_folder(name, "/nothing", repository.is_kept, largest=1000, limit=1000)
    finally:
        docker("rm", "--force", name)

    # The limit was reached after the first one. The others are known by their names.
    assert list(found.files.values()) in ([b"1\n"], [b"2\n"])
    assert found.names == {"src/a.py", "big.db", "z.py"}
    assert found.is_whole


@pytest.mark.docker
def test_a_changed_project_comes_back_from_the_sandbox(
    folder: Path, run_id: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An agent that only asked something is told to go on. One that changed the project is not."""
    monkeypatch.setattr(standin, "ASK_RATE", 1.0)
    task, skill = read_cases(folder), tmp_path / "careful"
    skill.mkdir()
    (skill / "SKILL.md").write_text("---\nname: careful\ndescription: Care.\n---\nLook hard.\n")
    given = assignment(task, tmp_path / "work", PlannedReview(1, "none", 1, "wrong-sum"))

    def attempt(model: tuple[Model, str], own: Skill | None) -> Attempt:
        limits = {"budget_usd": 1.0, "minutes": 2.0}
        request = ReviewRequest(
            *(run_id, f"try-{bool(own)}", given.workspace, given.prompt, given.answer_file),
            *(own, *model),
            **limits,
        )
        return sandbox.run_review(request, lambda call: None)

    with standin.stand_in(task, Prices(0.3, 0.3, 0.006, 1.2)) as model:
        without, asked = attempt(model, None), attempt(model, check_skill(skill))

    assert (without.told_to_go_on, asked.told_to_go_on) == (False, True)
    for found in (without, asked):
        assert found.outcome is Outcome.FINISHED, found.detail
        # The tests that the agent ran leave other files, and those are not a part of its change.
        assert changes.from_text(found.answer or "").keys() == {"shop/sums.py"}


def test_the_project_that_is_judged_starts_as_the_agent_got_it(folder: Path) -> None:
    task = read_cases(folder)

    assert isinstance(task, CaseSet)
    assert project_of(task.problems[0])["shop/sums.py"] == b"def add(a, b):\n    return a - b\n"
