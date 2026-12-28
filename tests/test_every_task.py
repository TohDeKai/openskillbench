"""What must hold for every review task, whatever its project does."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from task_project import all_bugs, build, changed_files, git, run_project_tests, with_bugs

from openskillsbench.tasks import TASKS_FOLDER, load_task

TASK_IDS = sorted(path.parent.name for path in TASKS_FOLDER.glob("*/answers.json"))
GIVEAWAYS = r"\b(bugs?|planted|todo|fixme|hack|benchmark|openskillsbench)\b"

every_task = pytest.mark.parametrize("task_id", TASK_IDS)


@pytest.fixture
def project(task_id: str, tmp_path: Path) -> Path:
    return build(task_id, all_bugs(task_id), tmp_path / "project")


@every_task
def test_the_command_in_the_instructions_shows_the_whole_change(
    task_id: str, project: Path
) -> None:
    commands = re.findall(r"`git ([^`]+)`", load_task(task_id).prompt)

    assert len(commands) == 1
    shown = git(project, *commands[0].split())
    assert set(re.findall(r"^\+\+\+ b/(.+)$", shown, re.MULTILINE)) == changed_files(project)


@every_task
def test_the_projects_own_tests_pass_with_every_bug_with_none_and_before(
    task_id: str, project: Path, tmp_path: Path
) -> None:
    right = build(task_id, (), tmp_path / "right")

    with_change = run_project_tests(project)

    assert run_project_tests(right) == with_change
    git(project, "reset", "--quiet", "--hard", "HEAD")
    assert run_project_tests(project) < with_change


@every_task
def test_nothing_in_the_workspace_gives_the_answers_away(task_id: str, project: Path) -> None:
    everything = git(project, "log", "--all", "--patch", "--format=%B") + git(
        project, "diff", "HEAD"
    )
    task = with_bugs(task_id, all_bugs(task_id))

    assert "answers" not in {Path(name).stem for name in git(project, "ls-files").split()}
    for item in task.bugs + task.look_alikes:
        for secret in (item.id, item.title, item.why):
            assert secret not in everything
    assert not re.search(GIVEAWAYS, everything, re.I)


@every_task
def test_the_prompt_gives_nothing_away(task_id: str) -> None:
    task = with_bugs(task_id, all_bugs(task_id))

    assert "findings.json" in task.prompt
    assert not re.search(r"\b(skills?|planted|six|6|benchmark|look-alikes?)\b", task.prompt, re.I)
    assert not any(place.file in task.prompt for bug in task.bugs for place in bug.places)


@every_task
def test_every_name_in_an_explanation_is_in_the_project(task_id: str, project: Path) -> None:
    files = git(project, "ls-files").split()
    text = "\n".join([*files, *((project / file).read_text() for file in files)])
    task = with_bugs(task_id, all_bugs(task_id))

    for item in task.bugs + task.look_alikes:
        for name in re.findall(r"\w+(?:[_/.]\w+)+", item.why):
            assert name in text, f"{item.id} names {name}"


@every_task
def test_each_bug_can_be_left_out_or_planted_alone(task_id: str) -> None:
    bugs = all_bugs(task_id)

    for bug in bugs:
        assert [item.id for item in with_bugs(task_id, [bug]).bugs] == [bug]
        assert len(with_bugs(task_id, set(bugs) - {bug}).bugs) == len(bugs) - 1
    assert with_bugs(task_id, ()).bugs == ()
