import json
import os
import pty
import re
import signal
import subprocess
import sys
from collections.abc import Callable
from dataclasses import replace
from http.client import HTTPConnection
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit

import problem_files
import pytest
from bug_files import make_task as make_bugs
from design_files import finish, small_set
from test_runs import make_order, start

from openskillsbench import runs, sandbox, tasks
from openskillsbench.cli import main
from openskillsbench.designs import live
from openskillsbench.designs.choices import Choices, save_choices
from openskillsbench.model import AnyTask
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
    assert "With 2 problems and 1 repeat" in capsys.readouterr().err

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
    assert "uv run openskillsbench download small" in capsys.readouterr().err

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
def test_measuring_bugs_judges_each_fix_and_shows_it(
    folder: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    make_bugs(folder / "tasks/shop-bugs", "wrong-sum", "wrong-tax")
    monkeypatch.setattr(tasks, "TASKS_FOLDER", folder / "tasks")
    monkeypatch.chdir(folder)
    Path("settings.toml").write_text(SETTINGS.replace('"refunds"', '"shop-bugs"'))

    assert main([*TRY]) == 1
    assert "Add --no-skill-only" in capsys.readouterr().err
    assert main([*TRY, "--no-skill-only"]) == 0

    assert re.search(
        r"^ 2 of 2  No skill  wrong-(sum|tax): (not )?fixed  ", capsys.readouterr().out, re.M
    )
    [run] = (folder / "runs").iterdir()
    page = (run / "results.html").read_text()
    assert "Measuring the bugs" in page
    assert page.count("<del>-    return a - b</del>") == 2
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


@pytest.fixture
def given(monkeypatch: pytest.MonkeyPatch) -> Callable[[AnyTask], None]:
    """Makes the program load this task, and not look for Docker."""
    monkeypatch.setattr(sandbox, "check_docker", lambda: None)
    return lambda task: monkeypatch.setattr(runs, "task_of", lambda run: task)


def test_only_a_finished_run_of_the_same_designs_can_be_judged(
    tmp_path: Path, given: Callable[[AnyTask], None], capsys: pytest.CaptureFixture[str]
) -> None:
    designs = finish(tmp_path / "designs", small_set())
    begun = start(tmp_path / "begun", replace(make_order(tmp_path / "begun", 1), task=small_set()))
    order = make_order(tmp_path / "reviews")
    reviews = start(tmp_path / "reviews", order)

    def message(folder: Path, task: AnyTask) -> str:
        given(task)
        assert main(["judge", str(folder), "--no-open"]) == 1
        return capsys.readouterr().err

    assert "no designs to choose between" in message(reviews.folder, order.task)
    assert "6 of 6 pages are not made yet" in message(begun.folder, small_set())
    changed = replace(small_set(), fingerprint="briefs-2")
    assert "The briefs have changed" in message(designs.folder, changed)


def test_after_the_reveal_judging_only_shows_the_results(
    tmp_path: Path,
    given: Callable[[AnyTask], None],
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(live, "copy_fonts", lambda to: None)
    run = finish(tmp_path, small_set())
    places = {f"brief-{n}-1": {"none": 2, "a": 1, "b": 2} for n in (1, 2)}
    save_choices(run, Choices(places, is_revealed=True))
    given(small_set())

    assert main(["judge", str(run.folder), "--no-open"]) == 0

    said = capsys.readouterr().out
    assert "You have chosen in every round already." in said
    assert f"Results: {run.folder / 'results.html'}" in said
    assert json.loads((run.folder / "results.json").read_text())["rounds"] == places


def design_settings(folder: Path, *briefs: str) -> None:
    chosen = SETTINGS.replace('"refunds"', f'"pages"\nbriefs = {json.dumps(briefs)}')
    (folder / "settings.toml").write_text(chosen)


def test_designs_are_not_made_without_something_to_rank_them_against(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    design_settings(folder, "ferry")
    settings = str(folder / "settings.toml")

    assert main(["compare", settings, "--stand-in", "--yes", "--no-skill-only"]) == 1

    assert "leave --no-skill-only out" in capsys.readouterr().err


@pytest.mark.docker
def test_heroes_and_the_thinking_that_was_set_are_named_before_anything_starts(
    folder: Path,
) -> None:
    text = SETTINGS.replace('"refunds"', '"heroes"').replace('"flash"', '"flash"\nthinking = "low"')
    (folder / "settings.toml").write_text(text)

    asked = run_program(folder, "compare", "settings.toml", key="fake-key-123", answer="n\n")

    assert "Task      Heroes, the first screen of a web page" in asked.stdout
    assert "Model     flash at https://api.example.com/anthropic, low thinking" in asked.stdout
    assert "Pages     30 to do, 0 already done, 1 for each brief and setup" in asked.stdout
    assert "$0.65 to $3.96 for what is to do. This is a guess." in asked.stdout


@pytest.mark.docker
def test_designs_are_made_judged_blind_and_then_shown_with_their_makers(folder: Path) -> None:
    design_settings(folder, "recipe")
    asked = run_program(folder, "compare", "settings.toml", key="fake-key-123", answer="n\n")
    assert "Pages     3 to do, 0 already done, 1 for each brief and setup" in asked.stdout
    assert "Rounds    1 for you to judge" in asked.stdout
    assert "A clear answer takes at least 7." in asked.stdout
    assert "$0.36 to $0.85 for what is to do. This is a guess." in asked.stdout

    made = run_program(folder, "compare", "settings.toml", "--stand-in", "--yes", "--no-open")

    assert made.returncode == 0, made.stderr
    [run] = (folder / "runs").iterdir()
    assert f"uv run openskillsbench judge runs/{run.name}" in made.stdout
    progress = [line for line in made.stdout.splitlines() if " of 3 " in line]
    assert len(progress) == 3
    assert all("recipe: page made" in line for line in progress)
    assert not any(maker in "".join(progress) for maker in ("careful", "quick", "skill"))
    assert "careful cost" not in (run / "results.html").read_text()
    for transcript in run.glob("reviews/*/attempt-1/transcript.jsonl"):
        # The model got its picture: it went through Claude Code and the proxy.
        assert '"media_type":"image/png"' in transcript.read_text().replace(" ", "")
        calls = (transcript.parent / "calls.jsonl").read_text().splitlines()
        review = json.loads((transcript.parents[1] / "review.json").read_text())
        # The stand-in may ask something first, and is then told to go on.
        assert [json.loads(call)["status"] for call in calls] == [200] * (
            5 + review["told_to_go_on"]
        )

    stopped = judge(folder, run, stop=True)
    assert stopped.returncode == 130
    assert f"To go on:\n  uv run openskillsbench judge runs/{run.name}" in stopped.stderr
    ended = judge(folder, run, stop=False)
    assert ended.returncode == 0, ended.stderr
    results = json.loads((run / "results.json").read_text())
    assert sorted(results["rounds"]["recipe-1"].values()) == [1, 2, 3]
    page = (run / "results.html").read_text()
    assert "Who made what" in page
    links = set(re.findall(r'href="(live/[^"]+)"', page))
    assert len(links) == 3 and all((run / link).exists() for link in links)
    assert len(list((run / "live/fonts").iterdir())) > 60


def judge(folder: Path, run: Path, stop: bool) -> subprocess.CompletedProcess[str]:
    """Open the page for judging. Then stop it with Ctrl-C, or choose and ask who made what."""
    program = subprocess.Popen(
        [*PROGRAM, "judge", f"runs/{run.name}", "--no-open"],
        cwd=folder,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
        preexec_fn=accept_ctrl_c_even_when_the_tests_run_in_the_background,
    )
    assert program.stdout
    address = next(line.split()[-1] for line in program.stdout if "Choose here" in line)
    if stop:
        os.killpg(program.pid, signal.SIGINT)
    else:
        assert post(f"{address}1", "place-0=2&place-1=1&place-2=3") == 303
        assert post(f"{address}end", "") == 200
    out, error = program.communicate(timeout=60)
    return subprocess.CompletedProcess(program.args, program.returncode, out, error)


def post(address: str, form: str) -> int:
    parts = urlsplit(address)
    connection = HTTPConnection("127.0.0.1", parts.port, timeout=10)
    connection.request("POST", parts.path, form, {"Origin": f"http://{parts.netloc}"})
    return connection.getresponse().status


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
    assert "uv run openskillsbench compare settings.toml --stand-in --yes --no-open" in error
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
