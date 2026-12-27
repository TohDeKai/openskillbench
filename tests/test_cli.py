import json
import os
import pty
import signal
import subprocess
import sys
from pathlib import Path

import pytest

from openskillsbench.cli import main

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
        text = f"---\nname: {name}\ndescription: Reviews code.\n---\nLook for bugs.\n"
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
    assert "$0.070 to $0.25 for the reviews to do. This is a guess." in said_no.stdout
    assert "fake-key-123" not in said_no.stdout + said_no.stderr + no_terminal.stderr
    assert not (folder / "runs").exists()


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
