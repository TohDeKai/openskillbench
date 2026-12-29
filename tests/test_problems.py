import json
import os
import subprocess
from pathlib import Path

import problem_files
import pytest

from openskillsbench.model import Check, PlannedReview, Problem, ProblemSet, UserError
from openskillsbench.problems import assignment, read_problem_set, read_titles


@pytest.fixture(autouse=True)
def cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    return tmp_path / "cache" / "openskillsbench"


@pytest.fixture
def small(tmp_path: Path) -> ProblemSet:
    return problem_files.small_set(tmp_path)


def problem(task: ProblemSet, name: str) -> Problem:
    return next(problem for problem in task.problems if problem.id == name)


def test_only_problems_of_the_wanted_kind_with_one_right_answer_are_read(small: ProblemSet) -> None:
    assert [problem.id for problem in small.problems] == ["largest", "sum"]


def test_the_titles_to_choose_from_are_those_of_the_task_and_are_read_once(
    tmp_path: Path, cache: Path
) -> None:
    folder = problem_files.make_task(tmp_path / "task", cache)

    assert read_titles(folder) == (("largest", "Largest"), ("sum", "Sum"))
    (file,) = cache.iterdir()
    file.write_text("This would take a while to read again.")
    assert read_titles(folder) == (("largest", "Largest"), ("sum", "Sum"))


def test_titles_that_are_not_downloaded_yet_say_how_to_get_them(tmp_path: Path) -> None:
    folder = problem_files.make_task(tmp_path / "task", tmp_path / "elsewhere")

    with pytest.raises(UserError, match="not on this computer yet"):
        read_titles(folder)


def test_a_problem_is_read_with_its_text_samples_and_hidden_tests(small: ProblemSet) -> None:
    found = problem(small, "sum")

    assert found.title == "Sum"
    assert found.statement == "Read N and then N numbers. Print their sum."
    assert found.function == ""
    assert found.samples == (Check("3\n1 2 3\n", "6\n"),)
    assert found.hidden == (Check("2\n40 2\n", "42\n"), Check("1\n-7777\n", "-7777"))
    assert problem(small, "largest").function == "largest"


def test_hidden_tests_that_would_run_code_when_read_are_refused(tmp_path: Path) -> None:
    class Attack:
        def __reduce__(self) -> tuple[object, tuple[str]]:
            return os.system, (f"touch {tmp_path / 'attacked'}",)

    rows = [{**problem_files.entries()[0], "private_test_cases": problem_files.packed(Attack())}]
    task = problem_files.make_task(tmp_path / "task", tmp_path / "cache/openskillsbench", rows)

    with pytest.raises(UserError, match="sum cannot be read"):
        read_problem_set(task)

    assert not (tmp_path / "attacked").exists()


def test_a_name_that_could_leave_its_folder_is_refused(tmp_path: Path) -> None:
    rows = [{**problem_files.entries()[0], "question_id": "../../sum"}]
    task = problem_files.make_task(tmp_path / "task", tmp_path / "cache/openskillsbench", rows)

    with pytest.raises(UserError, match="cannot be read"):
        read_problem_set(task)


def test_a_file_that_is_missing_or_changed_is_not_read(
    tmp_path: Path, small: ProblemSet, cache: Path
) -> None:
    [file] = cache.iterdir()
    file.write_bytes(file.read_bytes() + b"\n")
    with pytest.raises(UserError, match="is not the file this task was made for"):
        problem_files.small_set(tmp_path)

    file.unlink()
    with pytest.raises(UserError, match="openskillsbench download small"):
        problem_files.small_set(tmp_path)


def test_chosen_problems_make_another_task_in_any_order(tmp_path: Path, small: ProblemSet) -> None:
    one = problem_files.small_set(tmp_path, "sum")
    both = problem_files.small_set(tmp_path, "sum", "largest")

    assert [problem.id for problem in one.problems] == ["sum"]
    assert (small.is_chosen, one.is_chosen, both.is_chosen) == (False, True, True)
    assert both.fingerprint == problem_files.small_set(tmp_path, "largest", "sum").fingerprint
    assert both.fingerprint == small.fingerprint != one.fingerprint
    with pytest.raises(UserError, match="no problem called many, nothing"):
        problem_files.small_set(tmp_path, "sum", "nothing", "many")


def workspace(task: ProblemSet, name: str, folder: Path) -> tuple[str, Path]:
    given = assignment(task, folder, PlannedReview(1, "none", 1, name))
    assert given.answer_file == "solution.py"
    return given.prompt, given.workspace


def test_a_workspace_holds_the_problem_and_none_of_its_hidden_tests(
    tmp_path: Path, small: ProblemSet
) -> None:
    prompt, folder = workspace(small, "sum", tmp_path / "work")

    files = {path.name: path for path in folder.rglob("*") if ".git" not in path.parts}
    assert set(files) == {"problem.md", "samples", "1-input.txt", "1-output.txt"}
    assert "Print their sum." in files["problem.md"].read_text()
    assert files["1-input.txt"].read_text() == "3\n1 2 3\n"
    assert "“Sum”" in prompt
    assert "standard input" in prompt
    everything = prompt + "".join(p.read_text() for p in files.values() if p.is_file())
    assert "7777" not in everything
    assert "40 2" not in everything
    status = ["git", "-C", str(folder), "status", "--porcelain"]
    assert subprocess.check_output(status) == b""


def test_a_problem_about_a_method_starts_from_its_class(tmp_path: Path, small: ProblemSet) -> None:
    prompt, folder = workspace(small, "largest", tmp_path / "work")

    starter = (folder / "solution.py").read_text()
    assert "largest" in prompt
    assert "8123" not in prompt + starter
    namespace: dict[str, object] = {}
    exec(starter, namespace)  # noqa: S102
    assert "Solution" in namespace


def test_the_same_workspace_can_be_asked_for_again(tmp_path: Path, small: ProblemSet) -> None:
    assert workspace(small, "sum", tmp_path / "work") == workspace(small, "sum", tmp_path / "work")


def test_the_real_task_says_where_its_problems_come_from() -> None:
    folder = Path(problem_files.read_problem_set.__code__.co_filename).parents[1]
    about = json.loads((folder / "tasks/hard-problems/task.json").read_text())

    assert about["source"]["address"].startswith("https://huggingface.co/datasets/livecodebench/")
    assert "/main/" not in about["source"]["address"]
    assert len(about["left_out"]) == 7
