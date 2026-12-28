import json
import os
import pty
import re
import signal
import subprocess
import sys
from collections.abc import Callable
from io import BytesIO
from pathlib import Path

import problem_files
import pytest

from openskillsbench import tasks
from openskillsbench.cli import main
from openskillsbench.problems import source

SETTINGS = """
skills = ["careful", "quick"]
runs = 1
task = "refunds"
[model]
address = "https://api.example.com/anthropic"
name = "flash"
key = "OPENSKILLSBENCH_TEST_KEY"
[prices]
input = 0.30
cache_write = 0.30
cache_read = 0.006
output = 1.20
[limits]
total = 5.00
per_review = 0.50
minutes = 5
"""
PROGRAM = (str(Path(sys.executable).with_name("openskillsbench")),)


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    for name in ("careful", "quick"):
        (tmp_path / name).mkdir()
        # Two equal comparisons that start in the same second would share a run id.
        body = f"Look for bugs in {tmp_path.name}."
        text = f"---\nname: {name}\ndescription: Reviews code.\n---\n{body}\n"
        (tmp_path / name / "SKILL.md").write_text(text)
    (tmp_path / "settings.toml").write_text(SETTINGS)
    return tmp_path


def run_program(
    folder: Path, *arguments: str, key: str | None = None, answer: str | None = None
) -> subprocess.CompletedProcess[str]:
    environment = {k: v for k, v in os.environ.items() if k != "OPENSKILLSBENCH_TEST_KEY"}
    if key:
        environment["OPENSKILLSBENCH_TEST_KEY"] = key
    ours, theirs = pty.openpty()
    try:
        if answer:
            os.write(ours, answer.encode())
        return subprocess.run(
            [*PROGRAM, *arguments],
            cwd=folder,
            env=environment,
            stdin=theirs if answer else subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
    finally:
        os.close(ours)
        os.close(theirs)


def test_a_problem_the_user_can_fix_is_one_plain_message(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["compare", str(tmp_path / "nothing.toml"), "--stand-in"]) == 1
    assert main(["report", str(tmp_path)]) == 1

    messages = capsys.readouterr().err
    assert "is not a run folder" in messages
    assert "Traceback" not in messages


def test_a_task_that_is_still_being_measured_cannot_compare_skills(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    settings = folder / "settings.toml"
    settings.write_text(SETTINGS.replace('"refunds"', '"pauses"'))

    assert main(["compare", str(settings), "--stand-in", "--yes", "--no-open"]) == 1

    message = capsys.readouterr().err
    assert "It holds 18 bugs" in message
    assert "Add --no-skill-only to measure them." in message


@pytest.fixture
def problems(folder: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[..., int]:
    """Runs the program on the small made-up problems, in the folder with the settings."""
    problem_files.make_task(folder / "tasks/small", folder / "cache/openskillsbench")
    monkeypatch.setenv("XDG_CACHE_HOME", str(folder / "cache"))
    monkeypatch.setattr(tasks, "TASKS_FOLDER", folder / "tasks")
    monkeypatch.chdir(folder)

    def run(*arguments: str, chosen: str = "", times: int = 1) -> int:
        settings = SETTINGS.replace('"refunds"', f'"small"\n{chosen}')
        Path("settings.toml").write_text(settings.replace("runs = 1", f"runs = {times}"))
        return main([*arguments])

    return run


TRY = ("compare", "settings.toml", "--stand-in", "--yes", "--no-open")


def test_problems_must_be_chosen_and_be_enough_before_skills_are_compared(
    problems: Callable[..., int], capsys: pytest.CaptureFixture[str]
) -> None:
    assert problems(*TRY) == 1
    assert "Add --no-skill-only to see which ones it fails" in capsys.readouterr().err

    assert problems(*TRY, chosen='problems = ["sum", "largest"]') == 1
    assert "With 2 problems and runs = 1" in capsys.readouterr().err

    assert problems(*TRY, chosen='problems = ["sum", "sum"]') == 1
    assert "names the same problem twice" in capsys.readouterr().err


def test_missing_problems_are_explained_and_can_be_downloaded(
    problems: Callable[..., int],
    folder: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    [file] = (folder / "cache/openskillsbench").iterdir()
    data = file.read_bytes()
    file.unlink()
    assert problems(*TRY, "--no-skill-only") == 1
    assert "openskillsbench download small" in capsys.readouterr().err

    monkeypatch.setattr(source, "urlopen", lambda address, timeout: BytesIO(data[:-1]))
    assert problems("download", "small") == 1
    assert "is not the one this task was made for" in capsys.readouterr().err
    assert not list(file.parent.iterdir())

    monkeypatch.setattr(source, "urlopen", lambda address, timeout: BytesIO(data))
    assert problems("download", "small") == 0
    assert "https://example.com/problems.jsonl" in capsys.readouterr().out
    assert file.read_bytes() == data


def test_a_review_task_has_no_problems_to_choose_or_download(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    settings = folder / "settings.toml"
    settings.write_text(SETTINGS.replace('"refunds"', '"refunds"\nproblems = ["sum"]'))

    assert main(["compare", str(settings), "--stand-in"]) == 1
    assert main(["download", "refunds"]) == 1

    messages = capsys.readouterr().err
    assert "has no problems to choose" in messages
    assert "needs no download" in messages


@pytest.mark.docker
def test_measuring_tries_each_problem_without_a_skill(
    problems: Callable[..., int], folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert problems(*TRY, "--no-skill-only") == 0

    shown = capsys.readouterr().out
    assert "Tries     2 to do, 0 already done, only those without a skill" in shown
    assert re.search(r"^ 2 of 2  No skill  (sum|largest): (solved|wrong answer)  ", shown, re.M)
    [run] = (folder / "runs").iterdir()
    assert "Measuring the problems" in (run / "results.html").read_text()


@pytest.mark.docker
def test_problems_are_solved_judged_and_compared(
    problems: Callable[..., int], folder: Path
) -> None:
    assert problems(*TRY, chosen='problems = ["sum", "largest"]', times=3) == 0

    [run] = (folder / "runs").iterdir()
    results = json.loads((run / "results.json").read_text())
    assert results["reviews_finished"] == 18
    assert {it["score"]["result"] for it in results["reviews"]} == {"solved", "wrong answer"}
    solved = {it["problem"] for it in results["reviews"] if it["score"]["result"] == "solved"}
    assert solved == {"sum", "largest"}
    for review in results["reviews"]:
        assert review["skill_loaded"] == (review["setup"] != "none")
    label = f"label=openskillsbench.run={run.name}"
    assert not subprocess.check_output(["docker", "ps", "--all", "--quiet", "--filter", label])


@pytest.mark.docker
def test_nothing_starts_without_a_key_or_a_yes(folder: Path) -> None:
    no_key = run_program(folder, "compare", "settings.toml", "--yes")
    no_terminal = run_program(folder, "compare", "settings.toml", key="fake-key-123")
    said_no = run_program(folder, "compare", "settings.toml", key="fake-key-123", answer="n\n")

    assert no_key.returncode == 1
    assert "OPENSKILLSBENCH_TEST_KEY is not set" in no_key.stderr
    assert no_terminal.returncode == 1
    assert "--yes" in no_terminal.stderr
    assert said_no.returncode == 0
    assert "Nothing was started" in said_no.stdout
    assert "3 to do, 0 already done" in said_no.stdout
    assert "$0.070 to $0.25 for what is to do. This is a guess." in said_no.stdout
    assert "fake-key-123" not in said_no.stdout + said_no.stderr + no_terminal.stderr
    assert not (folder / "runs").exists()


@pytest.mark.docker
def test_the_reviews_without_a_skill_can_be_asked_for_alone(folder: Path) -> None:
    ask = ("compare", "settings.toml")
    alone = run_program(folder, *ask, "--no-skill-only", key="fake-key-123", answer="n\n")
    made_up = run_program(folder, *ask, "--no-skill-only", "--stand-in", "--yes", "--no-open")

    assert "1 to do, 0 already done, only those without a skill" in alone.stdout
    assert "$0.023 to $0.083 for what is to do. This is a guess." in alone.stdout
    assert made_up.returncode == 0, made_up.stderr
    (run,) = (folder / "runs").iterdir()
    assert [saved.parent.name[3:] for saved in run.glob("reviews/*/review.json")] == ["none-1"]
    everything = run_program(folder, *ask, "--stand-in", "--yes", "--no-open")
    assert "2 to do, 1 already done" in everything.stdout


def accept_ctrl_c_even_when_the_tests_run_in_the_background() -> None:
    signal.signal(signal.SIGINT, signal.SIG_DFL)


@pytest.mark.docker
def test_a_comparison_stopped_with_ctrl_c_goes_on_where_it_was(folder: Path) -> None:
    arguments = ("compare", "settings.toml", "--stand-in", "--yes", "--no-open")
    first = subprocess.Popen(
        [*PROGRAM, *arguments],
        cwd=folder,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
        preexec_fn=accept_ctrl_c_even_when_the_tests_run_in_the_background,
    )
    assert first.stdout
    assert any(line.lstrip().startswith("1 of 3") for line in first.stdout)
    os.killpg(first.pid, signal.SIGINT)
    _, error = first.communicate(timeout=60)

    assert first.returncode == 130
    assert "openskillsbench compare settings.toml --stand-in --yes --no-open" in error
    (run,) = (folder / "runs").iterdir()
    label = f"label=openskillsbench.run={run.name}"
    for kind in (("ps", "--all"), ("network", "ls")):
        assert not subprocess.check_output(["docker", *kind, "--quiet", "--filter", label])
    saved = {file: file.read_bytes() for file in run.glob("reviews/*/review.json")}
    assert len(saved) == 1

    second = run_program(folder, *arguments)

    assert second.returncode == 0, second.stderr
    assert "2 to do, 1 already done" in second.stdout
    assert "Nothing is spent" in second.stdout
    assert "bugs" not in second.stdout
    assert [folder.name for folder in (folder / "runs").iterdir()] == [run.name]
    assert all(file.read_bytes() == content for file, content in saved.items())
    results = json.loads((run / "results.json").read_text())
    assert results["reviews_finished"] == 3

    (run / "results.html").unlink()
    assert run_program(folder, "report", str(run)).returncode == 0
    assert "These numbers are made up." in (run / "results.html").read_text()
