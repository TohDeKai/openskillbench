import json
import re
import socket
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pytest
from app_browser import Browser, FakeSandbox, box, opened, wait_until
from design_files import finish, small_set
from test_app_library import add_skill
from test_judging import Browser as RankingBrowser

from openskillsbench.app import library, ranking, session
from openskillsbench.app.form import DEEPSEEK, model_id
from openskillsbench.designs import live
from openskillsbench.designs.choices import load_choices
from openskillsbench.model import UserError

__all__ = ["box"]

KEY = "sk-fake-key-0123456789"
REVIEW = {
    "skill_a": "careful (Claude Code)",
    "skill_b": "quick (Claude Code)",
    "task": "refunds",
    "runs": "1",
    "thinking": "",
    "total": "5",
    "per_review": "0.5",
    "minutes": "15",
}
FREE = {**REVIEW, "model": "stand-in"}
PAID = {**REVIEW, "model": model_id(DEEPSEEK)}


@pytest.fixture(autouse=True)
def no_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(DEEPSEEK.key_variable, raising=False)


@pytest.fixture
def home(tmp_path: Path) -> Path:
    for name in ("careful", "quick"):
        add_skill(tmp_path / "home/.claude/skills" / name)
    return tmp_path / "home"


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return tmp_path / "runs"


def start(app: Browser, **form: str) -> None:
    ready = app.post("check", **form)
    assert "Start" in ready.words, ready.words
    app.post("start", plan=ready.value("plan"))


def test_only_the_page_that_was_opened_can_use_the_app(
    root: Path, home: Path, box: FakeSandbox
) -> None:
    with opened(root, home) as app:
        assert app.get().status == 200
        assert app.ask("GET", "/").status == 404
        assert app.ask("GET", "/wrong/").status == 404
        assert app.ask("GET", app.start, Host="evil.example").status == 404
        for origin in ("https://evil.example", "null"):
            assert app.ask("POST", f"{app.start}check", FREE, Origin=origin).status == 404
        assert app.ask("POST", f"{app.start}check", FREE, Host="evil.example").status == 404

    assert not root.exists()


@pytest.mark.parametrize(
    ("cookie", "chosen"),
    [
        ("", ""),
        ("openskillsbench-look=dark", "dark"),
        ("other=1; openskillsbench-look=light; more=2", "light"),
        ("openskillsbench-look=", ""),
        ('openskillsbench-look="><script>', ""),
        ("openskillsbench-look=darker", ""),
        ("my-openskillsbench-look=dark", ""),
    ],
)
def test_the_app_opens_in_the_colours_that_were_chosen_before(
    root: Path, home: Path, cookie: str, chosen: str
) -> None:
    with opened(root, home) as app:
        page = app.ask("GET", app.start, Cookie=cookie).text

    switch = re.findall(r'name="look" id="[^"]+" value="([^"]*)"[^>]*?( checked)?>', page)
    assert [value for value, _ in switch] == ["light", "dark", ""]
    assert [value for value, is_checked in switch if is_checked] == [chosen]


def test_the_app_lets_no_other_page_show_it_or_add_scripts(root: Path, home: Path) -> None:
    with opened(root, home) as app:
        first, second = app.get(), app.get()

    rules = first.headers["Content-Security-Policy"]
    assert "default-src 'none'" in rules
    assert "frame-ancestors 'none'" in rules
    assert "unsafe" not in rules
    assert rules != second.headers["Content-Security-Policy"]
    assert first.headers["Cache-Control"] == "no-store"


def test_the_form_offers_the_skills_tasks_and_models_there_are(root: Path, home: Path) -> None:
    with opened(root, home) as app:
        page = app.get()

    for words in ("careful (Claude Code)", "quick (Claude Code)"):
        assert f'value="{words}"' in page.text
    for words in ("Heroes, the first screen of a web page", "Hard programming problems"):
        assert words in page.words
    assert "deepseek-flash" in page.words
    assert "api.deepseek.com" in page.words


def test_a_free_trial_goes_from_the_form_to_its_results(
    root: Path, home: Path, box: FakeSandbox
) -> None:
    shown: list[str] = []
    with opened(root, home, shown) as app:
        ready = app.post("check", **FREE)
        assert "with careful, with quick, and with no skill" in ready.words
        assert "Nothing is spent" in ready.words
        assert not root.exists()

        app.post("start", plan=ready.value("plan"))
        done = app.wait_for("done")
        assert "3 of 3" in done.words
        assert done.words.count("1 of 1 done") == 3
        assert "The results are ready" in done.words
        assert "Everything here is made up" in done.words

        (run,) = root.iterdir()
        app.post(f"runs/{run.name}/open")

    assert len(box.requests) == 3
    assert [unquote(urlsplit(it).path) for it in shown] == [str(run / "results.html")]
    assert "These numbers are made up." in (run / "results.html").read_text()


def test_what_was_typed_stays_when_something_is_wrong_except_the_key(
    root: Path, home: Path, box: FakeSandbox
) -> None:
    with opened(root, home) as app:
        page = app.post("check", **{**PAID, "skill_b": "<b>none</b>", "runs": "x", "key": KEY})

    assert page.status == 422
    assert "Type a whole number above zero." in page.words
    assert page.value("skill_a") == "careful (Claude Code)"
    assert page.value("skill_b") == "<b>none</b>"
    assert "<b>none</b>" not in page.text
    assert KEY not in page.text


def test_a_skill_that_cannot_be_used_is_told_at_its_field(
    root: Path, home: Path, box: FakeSandbox
) -> None:
    with opened(root, home) as app:
        page = app.post("check", **{**FREE, "skill_b": str(home)})

    assert page.status == 422
    before_the_field, after = page.text.split('name="skill_b"')
    assert "It has no SKILL.md file" in after
    assert "It has no SKILL.md file" not in before_the_field


def test_a_real_model_needs_a_key_and_says_what_it_may_cost_before_it_starts(
    root: Path, home: Path, box: FakeSandbox
) -> None:
    with opened(root, home) as app:
        without = app.post("check", **PAID)
        assert "Type the API key for api.deepseek.com" in without.words

        ready = app.post("check", **PAID, key=KEY)
        assert "$0.070 to $0.25" in ready.words
        assert "$5.00 in total" in ready.words
        assert not box.requests

        app.post("start", plan=ready.value("plan"))
        app.wait_for("done")

    assert {request.key for request in box.requests} == {KEY}
    assert {request.model.address for request in box.requests} == {DEEPSEEK.address}


def test_a_model_on_this_computer_is_free_and_asks_for_no_key(
    root: Path, home: Path, box: FakeSandbox
) -> None:
    box.cost = 0.0
    with opened(root, home) as app, socket.create_server(("127.0.0.1", 0)) as server:
        address = f"http://localhost:{server.getsockname()[1]}"
        local = {
            **REVIEW,
            "model": "local",
            "local_address": address,
            "local_name": "qwen",
            "context": "65536",
        }
        ready = app.post("check", **local)
        assert "This one is free" in ready.words
        assert "made up" not in ready.words
        assert "$" not in ready.words

        app.post("start", plan=ready.value("plan"))
        now = app.wait_for("done")
        assert "used of" not in now.words

        # It is offered from now on, still without a key.
        assert "qwen" in app.get().words
        assert "Needs no key" in app.get().words
        again = app.post("check", **{**REVIEW, "runs": "2", "model": f"qwen at {address}"})
        assert "This one is free" in again.words

    assert {request.model.context for request in box.requests} == {65_536}


def test_a_local_model_that_does_not_run_is_told_at_once(
    root: Path, home: Path, box: FakeSandbox
) -> None:
    with socket.create_server(("127.0.0.1", 0)) as server:
        address = f"http://localhost:{server.getsockname()[1]}"
    local = {"model": "local", "local_address": address, "local_name": "q", "context": "65536"}
    with opened(root, home) as app:
        assert f"Nothing answers at {address}" in app.post("check", **REVIEW, **local).words


def test_the_key_is_kept_for_its_own_address_and_shown_or_saved_nowhere(
    root: Path, home: Path, box: FakeSandbox, capfd: pytest.CaptureFixture[str]
) -> None:
    prices = {f"price_{name}": "1" for name in ("input", "output", "cache_read", "cache_write")}
    elsewhere = {**PAID, **prices, "model": "other", "address": "https://x.example", "name": "x"}
    with opened(root, home) as app:
        pages = [app.post("check", **PAID, key=KEY)]
        app.post("start", plan=pages[0].value("plan"))
        app.wait_for("done")
        pages += [app.get(name) for name in ("", "now", "now/state", "runs", "check")]

        again = app.post("check", **{**PAID, "runs": "2"})
        assert "Start" in again.words
        assert "Type the API key for x.example" in app.post("check", **elsewhere).words

    assert not any(KEY in page.text or KEY in str(page.headers) for page in pages)
    files = [file for file in root.rglob("*") if file.is_file()]
    assert files
    assert not any(KEY.encode() in file.read_bytes() for file in files)
    assert KEY not in "".join(capfd.readouterr())


def test_a_key_that_was_set_in_the_terminal_is_used(
    root: Path, home: Path, box: FakeSandbox, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(DEEPSEEK.key_variable, KEY)
    with opened(root, home) as app:
        assert DEEPSEEK.key_variable in app.get().words
        start(app, **PAID)
        app.wait_for("done")

    assert {request.key for request in box.requests} == {KEY}


def test_docker_that_is_off_is_told_before_anything_starts(
    root: Path, home: Path, box: FakeSandbox
) -> None:
    box.docker_problem = "Docker is not running. Start it and try again."
    with opened(root, home) as app:
        page = app.post("check", **FREE)

    assert box.docker_problem in page.words
    assert page.value("skill_a") == "careful (Claude Code)"


def test_a_comparison_can_be_stopped_and_goes_on_without_repeating_anything(
    root: Path, home: Path, box: FakeSandbox
) -> None:
    with opened(root, home) as app:
        box.go.clear()
        start(app, **FREE)
        assert box.started.wait(10)
        running = app.get("now").words
        assert "0 of 3" in running
        assert running.count("0 of 1 done") == 3
        app.post("stop")
        page = app.wait_for("stopped")
        assert "What is finished is saved" in page.words
        (run,) = root.iterdir()
        assert run.name in box.cleaned

        box.go.set()
        app.post("go-on", total="5", per_review="0.5")
        app.wait_for("done")

    assert [folder.name for folder in root.iterdir()] == [run.name]
    assert len(list(run.glob("reviews/*/review.json"))) == 3
    assert len(box.requests) == 4


def test_a_run_from_an_earlier_day_goes_on_from_the_list(
    root: Path, home: Path, box: FakeSandbox
) -> None:
    with opened(root, home) as app:
        box.go.clear()
        start(app, **FREE)
        assert box.started.wait(10)
        app.post("stop")
        app.wait_for("stopped")
    (run,) = root.iterdir()
    box.go.set()

    with opened(root, home) as app:
        listed = app.get("runs")
        assert "0 of 3" in listed.words
        assert f"?from={run.name}" in listed.text
        form = app.get(f"?from={run.name}")
        assert form.value("skill_a") == "careful (Claude Code)"
        ready = app.post("check", **FREE)
        assert run.name in ready.words
        app.post("start", plan=ready.value("plan"))
        app.wait_for("done")

    assert [folder.name for folder in root.iterdir()] == [run.name]


def test_a_new_form_starts_from_the_last_run_but_asks_for_both_skills_again(
    root: Path, home: Path, box: FakeSandbox
) -> None:
    with opened(root, home) as app:
        assert (app.get().value("skill_a"), app.get().value("skill_b")) == ("", "")
        start(app, **FREE)
        app.wait_for("done")
        # Back on the form in the same visit, what was typed is still there.
        assert app.get().value("skill_a") == "careful (Claude Code)"
    (run,) = root.iterdir()

    with opened(root, home) as app:
        fresh = app.get()
        asked = app.get(f"?from={run.name}")

    assert (fresh.value("skill_a"), fresh.value("skill_b")) == ("", "")
    assert re.search(r'name="task"\s+value="refunds" checked', fresh.text)
    assert re.search(r'name="model"\s+value="stand-in" checked', fresh.text)
    assert 'placeholder="Choose a code review skill"' in fresh.text
    assert asked.value("skill_b") == "quick (Claude Code)"


def test_the_list_begins_with_what_still_needs_someone(
    root: Path, home: Path, box: FakeSandbox
) -> None:
    with opened(root, home) as app:
        start(app, **FREE)
        app.wait_for("done")
        box.go.clear()
        box.started.clear()
        start(app, **{**FREE, "runs": "2"})
        assert box.started.wait(10)
        running = app.get("runs")
        app.post("stop")
        app.wait_for("stopped")
        stopped = app.get("runs")

    headings = [re.findall(r"<h([123])[^>]*>(.*?)</h", it.text) for it in (running, stopped)]
    for (title, first, unfinished, second, finished), says in zip(
        headings, ("Running now, 0 of 6 done", "Not finished, 0 of 6 done"), strict=True
    ):
        assert (title, first, second) == (("1", "My runs"), ("2", "Still open"), ("2", "Finished"))
        assert unfinished == ("3", says)
        # What came out of a run is what stands out, and not only which skills were in it.
        assert finished[0] == "3" and "too close to call" in finished[1]


def test_a_reached_limit_can_be_raised_on_the_same_page(
    root: Path, home: Path, box: FakeSandbox
) -> None:
    with opened(root, home) as app:
        start(app, **{**FREE, "total": "0.15"})
        page = app.wait_for("failed")
        assert "The total spending limit of $0.15 is reached" in page.words
        assert "settings file" not in page.words
        assert page.value("total") == "0.15"

        wrong = app.post("go-on", total="none", per_review="0.5")
        assert "Type a number above zero." in wrong.words
        app.post("go-on", total="1", per_review="0.5")
        app.wait_for("done")

    (run,) = root.iterdir()
    assert json.loads((run / "run.json").read_text())["settings"]["limits"]["total_usd"] == 1


def test_only_one_comparison_runs_at_a_time(root: Path, home: Path, box: FakeSandbox) -> None:
    with opened(root, home) as app:
        box.go.clear()
        start(app, **FREE)
        assert box.started.wait(10)
        other = app.post("check", **{**FREE, "runs": "2"})
        assert "Another comparison is running" in other.words
        refused = app.post("start", plan=other.value("plan"))
        assert "Another comparison is running" in refused.words
        box.go.set()
        app.wait_for("done")

    assert len(list(root.iterdir())) == 1


def test_starting_twice_with_the_same_page_starts_once(
    root: Path, home: Path, box: FakeSandbox
) -> None:
    with opened(root, home) as app:
        ready = app.post("check", **FREE)
        app.post("start", plan=ready.value("plan"))
        app.wait_for("done")
        app.post("start", plan=ready.value("plan"))
        app.wait_for("done")

    assert len(list(root.iterdir())) == 1


def test_a_fault_in_the_app_is_told_and_not_hidden(
    root: Path, home: Path, box: FakeSandbox, capfd: pytest.CaptureFixture[str]
) -> None:
    box.fails_with = RuntimeError("a surprise")
    with opened(root, home) as app:
        start(app, **FREE)
        page = app.wait_for("failed")

    assert "a fault in openskillsbench" in page.words
    assert "a surprise" in capfd.readouterr().err


def test_closing_the_app_stops_what_runs_and_cleans_up(
    root: Path, home: Path, box: FakeSandbox
) -> None:
    with opened(root, home) as app:
        box.go.clear()
        start(app, **FREE)
        assert box.started.wait(10)

    (run,) = root.iterdir()
    assert box.cleaned[-1] == run.name
    assert len(box.requests) == 1


def test_a_comparison_of_designs_hides_makers_and_single_costs_until_it_is_ranked(
    tmp_path: Path, root: Path, home: Path, box: FakeSandbox, monkeypatch: pytest.MonkeyPatch
) -> None:
    task = small_set()
    run = finish(tmp_path, task)
    monkeypatch.setattr(live, "copy_fonts", lambda to: None)
    for module in (library, ranking):
        monkeypatch.setattr(module, "load_task", lambda *_: task)
    shown: list[str] = []
    with opened(root, home, shown) as app:
        listed = app.get("runs")
        assert "Rank the pages" in listed.words
        assert "Open the results" not in listed.words
        assert app.post(f"runs/{run.id}/open").status == 409
        assert not shown

        moved = app.ask("GET", f"{app.start}runs/{run.id}/rank")
        assert moved.status == 303
        rank = RankingBrowser(moved.headers["Location"])
        again = app.ask("GET", f"{app.start}runs/{run.id}/rank")
        assert again.headers["Location"] == moved.headers["Location"]
        assert app.start in rank.ask(f"{rank.start}1")[2].decode()
        rank.choose(1, 1, 2, 3)
        rank.choose(2, 1, 2, 3)
        goodbye = rank.ask(f"{rank.start}end", "POST")[2].decode()
        assert f"{app.start}runs" in goodbye

        wait_until(lambda: "Open the results" in app.get("runs").words, "ranked")

    assert load_choices(run).is_revealed
    assert (run.folder / "results.html").exists()


def test_a_ranking_that_cannot_open_says_why(
    tmp_path: Path, root: Path, home: Path, box: FakeSandbox, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = finish(tmp_path, small_set())
    for module in (library, ranking):
        monkeypatch.setattr(module, "load_task", lambda *_: small_set())
    box.docker_problem = "Docker is not running. Start it and try again."
    with opened(root, home) as app:
        page = app.get(f"runs/{run.id}/rank")

    assert box.docker_problem in page.words


def test_the_list_shows_a_damaged_run_and_no_page_for_an_unknown_one(
    tmp_path: Path, root: Path, home: Path
) -> None:
    folder = root / "20990101-000000-00000000"
    folder.mkdir(parents=True)
    (folder / "run.json").write_text("{")
    with opened(root, home) as app:
        assert "is damaged" in app.get("runs").words
        for name in ("nothing", "..", "%2e%2e", "../runs"):
            assert app.ask("POST", f"{app.start}runs/{name}/open").status == 404
            assert app.ask("GET", f"{app.start}runs/{name}/rank").status == 404


def test_an_empty_list_says_how_to_begin(root: Path, home: Path) -> None:
    with opened(root, home) as app:
        assert "No comparisons yet" in app.get("runs").words


def test_results_that_cannot_be_opened_are_told_with_their_place(
    root: Path, home: Path, box: FakeSandbox, monkeypatch: pytest.MonkeyPatch
) -> None:
    with opened(root, home) as app:
        start(app, **FREE)
        app.wait_for("done")
        (run,) = root.iterdir()
        page = app.post(f"runs/{run.name}/open")
        assert str(run / "results.html") in page.words

        def broken(*_: object) -> Path:
            raise UserError("The task has changed.")

        (run / "results.html").unlink()
        monkeypatch.setattr("openskillsbench.app.session.write_results", broken)
        assert "The task has changed." in app.post(f"runs/{run.name}/open").words


def test_results_from_an_older_version_can_still_be_opened(root: Path, home: Path) -> None:
    folder = root / "20250101-000000-00000000"
    folder.mkdir(parents=True)
    (folder / "run.json").write_text('{"schema": 1}')
    shown: list[str] = []
    with opened(root, home, shown) as app:
        assert "Open the results" not in app.get("runs").words
        (folder / "results.html").write_text("old results")

        assert "Open the results" in app.get("runs").words
        app.post(f"runs/{folder.name}/open")

    assert [unquote(urlsplit(it).path) for it in shown] == [str(folder / "results.html")]
    assert (folder / "results.html").read_text() == "old results"


def test_results_with_an_older_look_are_made_again(
    root: Path, home: Path, box: FakeSandbox
) -> None:
    with opened(root, home) as app:
        start(app, **FREE)
        app.wait_for("done")
        (run,) = root.iterdir()
        page = run / "results.html"
        page.write_text("old look")
        app.post(f"runs/{run.name}/open")

    assert "These numbers are made up." in page.read_text()


def test_results_that_cannot_be_made_again_keep_their_older_look(
    root: Path, home: Path, box: FakeSandbox, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_: object) -> None:
        raise UserError("The task has changed since the run.")

    shown: list[str] = []
    with opened(root, home, shown) as app:
        start(app, **FREE)
        app.wait_for("done")
        (run,) = root.iterdir()
        page = run / "results.html"
        page.write_text("old look")
        monkeypatch.setattr(session, "write_results", refuse)
        app.post(f"runs/{run.name}/open")

    assert page.read_text() == "old look"
    assert [unquote(urlsplit(it).path) for it in shown] == [str(page)]


def test_runs_that_cannot_go_on_are_put_together_below_the_others(
    root: Path, home: Path, box: FakeSandbox
) -> None:
    with opened(root, home) as app:
        start(app, **FREE)
        app.wait_for("done")
        for name in ("20250101-000000-00000000", "mine"):
            (root / name).mkdir()
            (root / name / "run.json").write_text('{"schema": 1}')
        listed = app.get("runs")

    others, old = listed.text.split('<details class="fold old">')
    assert "careful or quick" in others
    assert "2 runs that cannot go on" in old
    assert "1 January 2025, 00:00" in old
    assert ">mine<" in old


def test_a_run_whose_briefs_have_changed_is_not_offered_to_go_on(
    root: Path, home: Path, box: FakeSandbox, monkeypatch: pytest.MonkeyPatch
) -> None:
    with opened(root, home) as app:
        box.go.clear()
        start(app, **FREE)
        assert box.started.wait(10)
        app.post("stop")
        app.wait_for("stopped")
    (run,) = root.iterdir()
    (run / "results.html").write_text("as it was")
    monkeypatch.setattr(library, "is_changed", lambda run: True)
    shown: list[str] = []

    with opened(root, home, shown) as app:
        listed = app.get("runs")
        app.post(f"runs/{run.name}/open")

    assert "0 of 3 done" in listed.words
    assert "Its task has changed since, so it cannot go on." in listed.words
    assert f"?from={run.name}" not in listed.text
    assert (run / "results.html").read_text() == "as it was"
    assert len(shown) == 1


def test_a_folded_part_of_the_form_opens_when_something_in_it_is_wrong(
    root: Path, home: Path, box: FakeSandbox
) -> None:
    with opened(root, home) as app:
        first = app.get().text
        wrong = app.post("check", **{**FREE, "runs": "x"}).text

    assert 'class="fold extra"' in first
    assert not re.search(r'class="fold extra"[^>]* open>', first)
    assert re.search(r'class="fold extra"[^>]* open>', wrong)


def test_a_measured_task_shows_its_results_and_can_go_on(
    root: Path, home: Path, box: FakeSandbox
) -> None:
    shown: list[str] = []
    with opened(root, home, shown) as app:
        start(app, **{**FREE, "only": "refunds"})
        app.wait_for("done")
        listed = app.get("runs").words
        assert "1 of 3 done" in listed
        assert "Go on" in listed
        assert "Open the results" in listed
        app.post(f"runs/{next(root.iterdir()).name}/open")

    assert len(shown) == 1


def test_bugs_are_ticked_and_compared(root: Path, home: Path, box: FakeSandbox) -> None:
    box.answer = json.dumps({"notes.txt": "hello"})
    bugs = ["bug-reports/old-price", "bug-reports/double-charge"]
    asked = {**FREE, "task": "bug-reports", "runs": "3"}
    with opened(root, home) as app:
        too_few = app.post("check", **{**asked, "runs": "1"}, part=bugs)
        none = app.post("check", **asked)
        ready = app.post("check", **asked, part=bugs)

    assert (too_few.status, none.status, ready.status) == (422, 422, 200)
    assert "With 2 bugs and 1 repeat" in too_few.words
    assert "Tick at least one bug." in none.words
    assert "Bugs that people reported, 2 bugs" in ready.words
    assert "18 tries to do, 3 for each bug and setup" in ready.words
    assert "Hidden tests check every fix." in ready.words


def test_a_task_that_must_be_measured_first_says_what_to_tick(
    root: Path, home: Path, box: FakeSandbox
) -> None:
    with opened(root, home) as app:
        page = app.post("check", **{**FREE, "task": "pauses"})

    assert page.status == 422
    assert "Tick “Only without a skill” to measure it first." in page.words
    assert "--no-skill-only" not in page.words
