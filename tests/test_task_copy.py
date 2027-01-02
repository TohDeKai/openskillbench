"""Each run keeps a copy of what its task was, so that it can be scored again after an edit."""

import json
import shutil
from dataclasses import replace
from pathlib import Path

import problem_files
import pytest
from design_files import make_pages
from test_runs import make_order, start

from openskillsbench import compare, runs, tasks
from openskillsbench.app.library import Standing, past_runs
from openskillsbench.cli import main
from openskillsbench.model import ProblemSet, Task, UserError


@pytest.fixture
def scratch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Copies of some real tasks, to edit. The program reads its tasks from here."""
    folder = tmp_path / "tasks"
    for name in ("heroes", "refunds", "bug-reports"):
        shutil.copytree(tasks.TASKS_FOLDER / name, folder / name)
    problem_files.make_task(folder / "small", tmp_path / "cache/openskillsbench")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setattr(tasks, "TASKS_FOLDER", folder)
    return folder


def stand_in_order(tmp_path: Path, task_id: str, *chosen: str) -> runs.Order:
    """A free comparison, made ready as the command line and the app make it ready."""
    plain = make_order(tmp_path, 1)
    settings = replace(plain.settings, task=task_id, problems=chosen)
    task = tasks.load_task(task_id, chosen)
    return compare.make_order(settings, plain.setups, task, made_up=True)


def rename_brief(task: Path, old: str, new: str) -> None:
    about = json.loads((task / "task.json").read_text())
    for brief in about["briefs"]:
        brief["id"] = new if brief["id"] == old else brief["id"]
    (task / "task.json").write_text(json.dumps(about))
    (task / f"briefs/{old}.md").rename(task / f"briefs/{new}.md")


def edit_json(file: Path, change: dict[str, object]) -> None:
    file.write_text(json.dumps({**json.loads(file.read_text()), **change}))


def files_in(folder: Path) -> set[str]:
    return {path.relative_to(folder).as_posix() for path in folder.rglob("*") if path.is_file()}


@pytest.mark.parametrize(
    ("task_id", "chosen"),
    [("heroes", ("bakery", "todo-app")), ("bug-reports", ("double-charge",)), ("refunds", ())],
)
def test_a_run_keeps_only_what_scoring_needs_from_the_parts_it_used(
    scratch: Path, tmp_path: Path, task_id: str, chosen: tuple[str, ...]
) -> None:
    run = start(tmp_path, stand_in_order(tmp_path, task_id, *chosen))

    copy = runs.task_copy(run)

    assert copy == run.folder / "task" / task_id
    assert tasks.read_folder(copy, chosen).fingerprint == run.task_fingerprint
    copied = files_in(copy) - {"task.json"}
    if task_id == "heroes":
        assert copied == {"briefs/bakery.md", "briefs/todo-app.md"}
    elif task_id == "bug-reports":
        # The fixes are for the stand-in model and for testing the checks, not for scoring.
        project = copied - {"cases/double-charge/checks.py"}
        assert "cases/double-charge/checks.py" in copied
        assert "cases/double-charge/project/report.md" in project
        assert all(name.startswith("cases/double-charge/project/") for name in project)
    else:
        assert {"answers.json", "before/README.md"} <= copied
        assert all(name.split("/")[0] in ("answers.json", "before", "change") for name in copied)


def test_problems_are_kept_as_which_ones_and_the_fingerprint_of_their_download(
    scratch: Path, tmp_path: Path
) -> None:
    run = start(tmp_path, stand_in_order(tmp_path, "small"))
    left_out = {"many": "It has several right answers.", "sum": "Too easy."}
    edit_json(scratch / "small/task.json", {"left_out": left_out})

    task = runs.task_of(run)

    assert files_in(run.folder / "task/small") == {"task.json"}
    assert isinstance(task, ProblemSet)
    assert [it.id for it in tasks.load_task("small").problems] == ["largest"]
    assert [it.id for it in task.problems] == ["largest", "sum"]
    assert task.fingerprint == run.task_fingerprint


def test_a_new_stand_in_run_is_still_scored_after_one_of_its_briefs_is_renamed(
    scratch: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run = make_pages(start(tmp_path, stand_in_order(tmp_path, "heroes", "bakery", "todo-app")))
    rename_brief(scratch / "heroes", "bakery", "bread-shop")

    assert main(["report", str(run.folder)]) == 0

    assert f"Results: {run.folder / 'results.html'}" in capsys.readouterr().out
    results = json.loads((run.folder / "results.json").read_text())
    assert {it["problem"] for it in results["reviews"]} == {"bakery", "todo-app"}
    # A run from before there were copies fails as it always did.
    shutil.rmtree(run.folder / "task")
    assert main(["report", str(run.folder)]) == 1
    assert "The task 'heroes' has no brief called bakery." in capsys.readouterr().err


def test_a_run_without_a_copy_reads_the_packaged_task_as_before(
    scratch: Path, tmp_path: Path
) -> None:
    run = start(tmp_path, replace(stand_in_order(tmp_path, "heroes", "bakery"), task_folder=None))
    assert runs.task_copy(run) is None
    assert runs.task_of(run) == tasks.load_task("heroes", ("bakery",))

    rename_brief(scratch / "heroes", "bakery", "bread-shop")

    with pytest.raises(UserError, match="no brief called bakery"):
        runs.task_of(run)


def test_better_answers_count_while_the_model_sees_the_same_and_then_the_copy_does(
    scratch: Path, tmp_path: Path
) -> None:
    run = start(tmp_path, stand_in_order(tmp_path, "refunds"))
    first = runs.task_of(run)
    assert isinstance(first, Task)
    answers = json.loads((scratch / "refunds/answers.json").read_text())
    for bug in answers["bugs"]:
        bug["title"] = "A better title" if bug["id"] == first.bugs[0].id else bug["title"]
    (scratch / "refunds/answers.json").write_text(json.dumps(answers))

    better = runs.task_of(run)
    prompt = json.loads((scratch / "refunds/task.json").read_text())["prompt"]
    edit_json(scratch / "refunds/task.json", {"prompt": f"{prompt} Be quick."})
    copied = runs.task_of(run)

    assert isinstance(better, Task) and isinstance(copied, Task)
    assert better.folder == scratch / "refunds"
    assert better.bugs[0].title == "A better title"
    assert copied.folder == run.folder / "task/refunds"
    assert copied.bugs[0].title == first.bugs[0].title
    assert copied.fingerprint == run.task_fingerprint


def test_a_task_edited_while_the_run_starts_stops_it_and_leaves_nothing(
    scratch: Path, tmp_path: Path
) -> None:
    order = stand_in_order(tmp_path, "heroes", "bakery")
    (scratch / "heroes/briefs/bakery.md").write_text("Something else.")

    with pytest.raises(UserError, match="edited while this started"):
        start(tmp_path, order)

    assert list((tmp_path / "runs").iterdir()) == []


@pytest.mark.parametrize("has_copy", [True, False])
def test_pages_can_still_be_ranked_after_a_brief_is_renamed_only_with_a_copy(
    scratch: Path, tmp_path: Path, has_copy: bool
) -> None:
    run = make_pages(start(tmp_path, stand_in_order(tmp_path, "heroes", "bakery", "todo-app")))
    if not has_copy:
        shutil.rmtree(run.folder / "task")
    rename_brief(scratch / "heroes", "bakery", "bread-shop")

    (found,) = past_runs(tmp_path / "runs")

    assert found.standing is (Standing.TO_RANK if has_copy else Standing.CHANGED)


def test_a_run_whose_task_changed_still_cannot_go_on_with_more_tries(
    scratch: Path, tmp_path: Path
) -> None:
    start(tmp_path, stand_in_order(tmp_path, "heroes", "bakery"))
    rename_brief(scratch / "heroes", "bakery", "bread-shop")

    (found,) = past_runs(tmp_path / "runs")

    assert found.standing is Standing.CHANGED
