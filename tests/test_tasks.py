from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from openskillsbench.model import UserError
from openskillsbench.tasks import load_task, make_workspace, read_task


@pytest.fixture
def copy(tmp_path: Path) -> Path:
    folder = tmp_path / "refunds"
    shutil.copytree(load_task("refunds").folder, folder)
    return folder


def git(folder: Path, *arguments: str) -> str:
    done = subprocess.run(["git", *arguments], cwd=folder, check=True, capture_output=True)
    return done.stdout.decode().strip()


def recorded(folder: Path) -> tuple[str, str]:
    return git(folder, "log", "--all", "--format=%H"), git(folder, "write-tree")


def change_answers(folder: Path, change: Callable[[dict[str, Any]], object]) -> None:
    path = folder / "answers.json"
    answers = json.loads(path.read_text())
    change(answers)
    path.write_text(json.dumps(answers))


def test_a_task_loads_with_its_prompt_and_answers() -> None:
    task = load_task("refunds")

    assert task.id == "refunds"
    assert task.title and task.prompt and task.fingerprint
    assert load_task("refunds") == task


@pytest.mark.parametrize("task_id", ["nope", "", "..", "../tasks/refunds", "/etc"])
def test_an_unknown_task_is_refused_with_the_known_ones(task_id: str) -> None:
    with pytest.raises(UserError, match="refunds"):
        load_task(task_id)


@pytest.mark.parametrize(
    "change",
    [
        lambda answers: answers.pop("bugs"),
        lambda answers: answers["bugs"][0].pop("why"),
        lambda answers: answers["bugs"][0]["places"][0].update(lines=["not in the file"]),
        lambda answers: answers["bugs"][0]["places"][0].update(lines=[]),
        lambda answers: answers["bugs"][0]["places"][0].update(lines=[""]),
        lambda answers: answers["bugs"][0].pop("edits"),
        lambda answers: answers["bugs"][0]["edits"][0].update(right=["not in the file"]),
        lambda answers: answers["bugs"][0]["edits"][0].update(file="shop/gone.py"),
        lambda answers: answers.update(planted=["nope"]),
        lambda answers: answers["bugs"][0]["places"][0].update(file="shop/gone.py"),
        lambda answers: answers["bugs"][0].update(id=answers["look_alikes"][0]["id"]),
        lambda answers: answers["bugs"][0].update(places=answers["bugs"][1]["places"]),
        lambda answers: answers.update(bugs=[1]),
    ],
)
def test_wrong_answers_are_refused(copy: Path, change: Callable[[dict[str, Any]], object]) -> None:
    read_task(copy)
    change_answers(copy, change)

    with pytest.raises(UserError):
        read_task(copy)


@pytest.mark.parametrize("text", ["", "[]", "{", '{"title": "x"}', '{"title": 1, "prompt": "x"}'])
def test_a_broken_task_file_is_refused(copy: Path, text: str) -> None:
    (copy / "task.json").write_text(text)

    with pytest.raises(UserError):
        read_task(copy)


@pytest.mark.parametrize(
    "file", ["before/shop/staff.py", "change/shop/refunds.py", "change/README.md"]
)
def test_the_fingerprint_follows_every_file_that_matters(copy: Path, file: str) -> None:
    original = read_task(copy).fingerprint
    (copy / file).write_text((copy / file).read_text() + "\n")

    assert read_task(copy).fingerprint != original


def test_only_the_bugs_named_as_planted_are_in_the_project(copy: Path, tmp_path: Path) -> None:
    everything = read_task(copy)
    change_answers(copy, lambda answers: answers.update(planted=["week-of-eight-days"]))
    task = read_task(copy)

    make_workspace(task, tmp_path / "work")

    assert [bug.id for bug in task.bugs] == ["week-of-eight-days"]
    assert task.fingerprint != everything.fingerprint
    assert "timedelta(days=7)" in (tmp_path / "work/shop/reports.py").read_text()
    assert "store.tally.sold().copy()" in (tmp_path / "work/shop/reports.py").read_text()


def test_better_answers_can_score_a_saved_run_again(copy: Path) -> None:
    original = read_task(copy).fingerprint
    change_answers(copy, lambda answers: answers["bugs"][0].update(why="Said more clearly."))

    assert read_task(copy).fingerprint == original


def test_the_fingerprint_follows_the_prompt(copy: Path) -> None:
    original = read_task(copy).fingerprint
    (copy / "task.json").write_text(
        json.dumps({"title": "Refunds", "commit": "x", "prompt": "Review this."})
    )

    assert read_task(copy).fingerprint != original


def test_caches_change_neither_the_fingerprint_nor_the_workspace(
    copy: Path, tmp_path: Path
) -> None:
    make_workspace(read_task(copy), tmp_path / "clean")
    original = read_task(copy).fingerprint
    for name in (
        "change/shop/__pycache__/app.pyc",
        "before/.mypy_cache/x.json",
        "change/.DS_Store",
    ):
        (copy / name).parent.mkdir(exist_ok=True)
        (copy / name).write_text("left behind")

    make_workspace(read_task(copy), tmp_path / "used")

    assert read_task(copy).fingerprint == original
    assert recorded(tmp_path / "used") == recorded(tmp_path / "clean")


def test_the_workspace_holds_the_whole_change_uncommitted(copy: Path, tmp_path: Path) -> None:
    work = tmp_path / "work"

    make_workspace(read_task(copy), work)

    assert git(work, "branch", "--format=%(refname:short)") == "main"
    assert git(work, "rev-list", "--count", "HEAD") == "1"
    assert git(work, "diff", "--name-status", "HEAD").split("\n") == [
        "M\tREADME.md",
        "M\tshop/app.py",
        "M\tshop/books.py",
        "M\tshop/models.py",
        "A\tshop/refunds.py",
        "M\tshop/reports.py",
        "M\tshop/store.py",
        "M\ttests/shop_example.py",
        "A\ttests/test_refunds.py",
        "M\ttests/test_reports.py",
    ]


def test_the_users_git_settings_have_no_effect(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_workspace(load_task("refunds"), tmp_path / "plain")
    home = tmp_path / "home"
    hooks = home / "hooks"
    hooks.mkdir(parents=True)
    (hooks / "pre-commit").write_text("#!/bin/sh\nexit 1\n")
    (hooks / "pre-commit").chmod(0o755)
    (home / ".config/git").mkdir(parents=True)
    (home / ".config/git/ignore").write_text("*.py\n")
    (home / ".gitconfig").write_text(
        f"[core]\nhooksPath = {hooks}\nautocrlf = true\n[user]\nname = Someone\n"
        "email = someone@example.com\n[init]\ndefaultBranch = trunk\n"
    )
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.setenv("GIT_AUTHOR_NAME", "Someone")

    make_workspace(load_task("refunds"), tmp_path / "work")

    assert recorded(tmp_path / "work") == recorded(tmp_path / "plain")
    blocked = subprocess.run(["git", "commit", "--allow-empty", "-m", "x"], cwd=tmp_path / "work")
    assert blocked.returncode != 0


def test_a_folder_with_something_in_it_is_left_alone(tmp_path: Path) -> None:
    (tmp_path / "notes.txt").write_text("mine")

    with pytest.raises(UserError):
        make_workspace(load_task("refunds"), tmp_path)

    assert [path.name for path in tmp_path.iterdir()] == ["notes.txt"]
