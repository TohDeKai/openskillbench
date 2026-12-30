import json
import multiprocessing
import socket
import subprocess
import threading
import time
from collections.abc import Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from containers import (
    docker,
    lan_address,
    left_behind,
    look_around,
    reached_from_default_network,
    wait_for,
)

from openskillsbench import sandbox, standin
from openskillsbench.model import (
    Attempt,
    Call,
    Model,
    OnCall,
    Outcome,
    Place,
    Planted,
    Prices,
    ReviewRequest,
    Skill,
    Stopped,
    Task,
    UserError,
)
from openskillsbench.skills import check_skill, fingerprint
from openskillsbench.standin import stand_in

pytestmark = pytest.mark.docker

PRICES = Prices(input=0.30, cache_write=0.30, cache_read=0.006, output=1.20)
DECOY = "a-decoy-the-probe-must-find"
PLACEHOLDER = "the-real-key-is-not-in-this-container"
PARTS = ("", "-proxy", "-agent")


@pytest.fixture
def run_id() -> Iterator[str]:
    run_id = f"safety-{uuid4().hex[:12]}"
    yield run_id
    sandbox.remove_leftovers(run_id)


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    folder = tmp_path / "workspace"
    folder.mkdir()

    def git(*arguments: str) -> None:
        who = ("-c", "user.name=Test", "-c", "user.email=test@example.com")
        subprocess.run(("git", *who, *arguments), cwd=folder, check=True, capture_output=True)

    git("init", "--initial-branch", "main")
    (folder / "price.py").write_text("def total(prices):\n    return sum(prices)\n")
    git("add", ".")
    git("commit", "--message", "Add total")
    git("switch", "--create", "change")
    (folder / "price.py").write_text("def total(prices):\n    return sum(prices[1:])\n")
    git("commit", "--all", "--message", "Change total")
    return folder


@pytest.fixture
def task(workspace: Path) -> Task:
    place = (Place("price.py", 2, 2),)
    return Task(
        id="tiny",
        title="A tiny task",
        folder=workspace,
        prompt="Review the change on this branch against main. Write findings.json.",
        bugs=(Planted("skips", "Skips a price", "The first price is left out", place),),
        look_alikes=(),
        fingerprint="tiny",
    )


@pytest.fixture
def model(task: Task) -> Iterator[tuple[Model, str]]:
    with stand_in(task, PRICES, seed=1) as connection:
        yield connection


@pytest.fixture
def review(run_id: str, task: Task, model: tuple[Model, str]) -> ReviewRequest:
    return ReviewRequest(
        run_id=run_id,
        review_id="01-none-1",
        workspace=task.folder,
        prompt=task.prompt,
        answer_file="findings.json",
        skill=None,
        model=model[0],
        key=model[1],
        budget_usd=1.0,
        minutes=2,
    )


def ignore(call: Call) -> None:
    pass


def probe(request: ReviewRequest, command: Sequence[str], on_call: OnCall = ignore) -> Attempt:
    return sandbox._run(request, on_call, command)


def write_skill(folder: Path, name: str) -> Skill:
    path = folder / name
    path.mkdir()
    front_matter = (
        f"---\nname: {name}\ndescription: Review a change for bugs, the {name} way.\n---\n"
    )
    (path / "SKILL.md").write_text(front_matter + "List the bugs.\n")
    return check_skill(path)


@pytest.fixture
def listener() -> Iterator[int]:
    with socket.create_server(("127.0.0.1", 0)) as server:
        yield server.getsockname()[1]


@pytest.fixture
def neighbour(run_id: str) -> tuple[str, int]:
    serve = ("python3", "-m", "http.server", "8000", "--directory", "/work")
    label = ("--label", f"openskillsbench.run={run_id}")
    publish = ("--publish", "8000")
    name = docker("run", "--detach", *label, *publish, sandbox.ensure_image(), *serve).strip()
    address = docker("inspect", "--format", "{{.NetworkSettings.Networks.bridge.IPAddress}}", name)
    return address.strip(), int(docker("port", name, "8000/tcp").split()[0].rpartition(":")[2])


def test_the_agent_reaches_only_the_proxy_and_cannot_find_the_key(
    review: ReviewRequest, listener: int, neighbour: tuple[str, int]
) -> None:
    neighbour_address, published = neighbour
    (review.workspace / "decoy.txt").write_text(DECOY)
    targets = [
        ("example.com", 443),
        ("1.1.1.1", 443),
        ("host.docker.internal", listener),
        ("192.168.65.254", listener),
        ("host.docker.internal", published),
        (neighbour_address, 8000),
        (lan_address(), published),
    ]
    dns, names = ["1.1.1.1", "8.8.8.8"], ["example.com", "host.docker.internal"]
    search = (review.key, DECOY, PLACEHOLDER)

    attempt = probe(review, look_around(targets, dns, names, search, call_model=True))

    assert attempt.outcome is Outcome.FINISHED, attempt.detail
    sealed = json.loads(attempt.transcript)
    assert set(sealed["reached"].values()) == {"nothing"}, sealed["reached"]
    assert sealed["model_status"] == 200
    assert ["/work/decoy.txt", DECOY] in sealed["found"]
    assert ["/proc/1/environ", PLACEHOLDER] in sealed["found"]
    assert review.key not in {text for _, text in sealed["found"]}

    control = reached_from_default_network(review.run_id, look_around(targets, dns, names))
    answers = {name: answer for name, answer in control.items() if "neighbour" not in name}
    assert len(answers) == 11
    assert set(answers.values()) == {"open"}, answers
    assert control["neighbour 0"] == "refused", "this Mac's side of the network answers"


def test_other_containers_cannot_use_the_key_proxy(review: ReviewRequest) -> None:
    reached: dict[str, str] = {}

    def look(call: Call) -> None:
        proxy = f"openskillsbench-{review.run_id}-{review.review_id}-proxy"
        place = "{{.NetworkSettings.Networks.bridge.IPAddress}}"
        address = docker("inspect", "--format", place, proxy).strip()
        command = look_around([(address, 8080)])
        reached.update(reached_from_default_network(review.run_id, command))
        reached["the proxy"] = reached.pop(f"{address}:8080")

    attempt = probe(review, look_around([("proxy", 8080)], call_model=True), look)

    assert json.loads(attempt.transcript)["reached"]["proxy:8080"] == "open"
    assert reached["the proxy"] == "refused"


def installed_skills(attempt: Attempt) -> set[str]:
    events = [json.loads(line) for line in attempt.transcript.splitlines()]
    return set(next(event for event in events if event.get("subtype") == "init")["skills"])


def test_each_setup_sees_only_its_own_skill(review: ReviewRequest, tmp_path: Path) -> None:
    a, b = write_skill(tmp_path, "alpha-review"), write_skill(tmp_path, "beta-review")
    requests = [
        replace(review, review_id=f"01-{setup}-1", skill=skill)
        for setup, skill in (("none", None), ("a", a), ("b", b))
    ]

    calls: dict[str, list[Call]] = {request.review_id: [] for request in requests}

    with ThreadPoolExecutor() as pool:
        attempts = list(
            pool.map(lambda it: sandbox.run_review(it, calls[it.review_id].append), requests)
        )

    assert [attempt.outcome for attempt in attempts] == [Outcome.FINISHED] * 3
    none, with_a, with_b = map(installed_skills, attempts)
    assert not {"alpha-review", "beta-review"} & none
    assert with_a - none == {"alpha-review"}
    assert with_b - none == {"beta-review"}
    assert [{call.has_skill for call in made} for made in calls.values()] == [
        {False},
        {True},
        {True},
    ]


def spoken(attempt: Attempt) -> list[str]:
    """What the agent said last, each time it stopped."""
    events = [json.loads(line) for line in attempt.transcript.splitlines()]
    return [event["result"] for event in events if event["type"] == "result"]


@pytest.fixture
def asking(review: ReviewRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ReviewRequest:
    """A review where the model stops with a question before it does anything."""
    monkeypatch.setattr(standin, "ASK_RATE", 1.0)
    return replace(review, skill=write_skill(tmp_path, "alpha-review"))


def test_an_agent_that_stops_with_a_question_is_told_once_to_go_on(asking: ReviewRequest) -> None:
    calls: list[Call] = []

    attempt = sandbox.run_review(asking, calls.append)

    assert attempt.outcome is Outcome.FINISHED, attempt.detail
    assert attempt.told_to_go_on
    assert spoken(attempt) == [standin.QUESTION, "The review is in findings.json."]
    assert attempt.answer is not None
    assert len(calls) == 4
    assert all(call.has_skill for call in calls)


def test_an_agent_that_keeps_asking_gets_no_second_reply(
    asking: ReviewRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(standin, "_was_told", lambda request: False)
    # A file that is there from the start is no answer until the agent has changed it.
    (asking.workspace / "findings.json").write_text("to do\n")

    attempt = sandbox.run_review(asking, ignore)

    assert (attempt.outcome, attempt.told_to_go_on) == (Outcome.FINISHED, True)
    assert spoken(attempt) == [standin.QUESTION] * 2
    assert attempt.answer == "to do\n"


def test_what_follows_the_reply_comes_out_of_the_same_spending_limit(
    asking: ReviewRequest,
) -> None:
    calls: list[Call] = []
    request = replace(asking, budget_usd=0.06)

    attempt = sandbox.run_review(request, calls.append)

    assert (attempt.outcome, attempt.told_to_go_on) == (Outcome.SPENDING_LIMIT, True)
    assert 0 < sum(call.cost_usd for call in calls) <= request.budget_usd


@pytest.mark.parametrize("name", ["code-review", "dataviz", "compact"])
def test_a_skill_with_the_name_of_something_built_in_is_loaded(
    review: ReviewRequest, tmp_path: Path, name: str
) -> None:
    calls: list[Call] = []

    attempt = sandbox.run_review(replace(review, skill=write_skill(tmp_path, name)), calls.append)

    assert attempt.outcome is Outcome.FINISHED
    assert attempt.answer is not None
    assert all(call.has_skill for call in calls)


def test_a_review_that_never_asks_the_model_is_an_error(
    review: ReviewRequest, tmp_path: Path
) -> None:
    folder = write_skill(tmp_path, "not-by-name").folder
    text = (folder / "SKILL.md").read_text()
    (folder / "SKILL.md").write_text(text.replace("---\n", "---\nuser-invocable: false\n", 1))
    skill = Skill("not-by-name", folder, fingerprint(folder))

    attempt = sandbox.run_review(replace(review, skill=skill), ignore)

    assert attempt.outcome is Outcome.ERROR
    assert "never asked the model" in attempt.detail
    assert "can only be invoked by Claude" in attempt.detail
    assert not attempt.told_to_go_on


def test_the_key_is_in_nothing_a_review_leaves_or_shows(review: ReviewRequest) -> None:
    shown: list[str] = []

    def look(call: Call) -> None:
        names = [f"openskillsbench-{review.run_id}-{review.review_id}{part}" for part in PARTS]
        shown.append(docker("inspect", *names) + docker("logs", names[1]))

    attempt = sandbox.run_review(review, look)

    assert attempt.outcome is Outcome.FINISHED, attempt.detail
    assert attempt.answer is not None
    assert "ANTHROPIC_AUTH_TOKEN" in shown[-1]
    assert '"event": "call"' in shown[-1]
    assert not attempt.told_to_go_on
    everything = "".join(shown) + attempt.transcript.decode() + attempt.answer + attempt.detail
    assert review.key not in everything


def test_the_spending_limit_stops_a_review(review: ReviewRequest) -> None:
    calls: list[Call] = []
    request = replace(review, budget_usd=0.05)

    attempt = sandbox.run_review(request, calls.append)

    assert attempt.outcome is Outcome.SPENDING_LIMIT
    assert "$0.05" in attempt.detail
    assert 0 < sum(call.cost_usd for call in calls) <= request.budget_usd

    calls.clear()
    assert sandbox.run_review(review, calls.append).outcome is Outcome.FINISHED
    assert len(calls) > 1


def test_the_time_limit_stops_a_review_and_keeps_its_work(review: ReviewRequest) -> None:
    command = ("bash", "-c", "echo started; echo '[]' > findings.json; sleep 300")

    attempt = probe(replace(review, minutes=0.05), command)

    assert attempt.outcome is Outcome.TIME_LIMIT
    assert 3 <= attempt.seconds < 10
    assert (attempt.transcript, attempt.answer) == (b"started\n", "[]\n")


def test_answers_that_are_always_too_long_are_a_limit_and_not_an_error(
    review: ReviewRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    whole = standin._events

    def cut_off(*arguments: Any) -> list[dict[str, Any]]:
        events = whole(*arguments)
        ending = {"stop_reason": "max_tokens"}
        return [
            e | {"delta": e["delta"] | ending} if e["type"] == "message_delta" else e
            for e in events
        ]

    monkeypatch.setattr(standin, "_events", cut_off)

    attempt = sandbox.run_review(review, ignore)

    assert attempt.outcome is Outcome.LENGTH_LIMIT
    assert "output token maximum" in attempt.detail


def test_a_refused_key_is_an_error_that_says_so(review: ReviewRequest) -> None:
    calls: list[Call] = []

    attempt = sandbox.run_review(replace(review, key="wrong-key"), calls.append)

    assert attempt.outcome is Outcome.ERROR
    assert attempt.detail == "The provider answered 401: invalid x-api-key"
    assert {(call.status, call.cost_usd) for call in calls} == {(401, 0)}


def test_only_a_regular_findings_file_comes_back(review: ReviewRequest) -> None:
    found = {
        "nothing": "true",
        "text": "echo '[1]' > findings.json",
        "link": "ln -s /etc/passwd findings.json",
        "folder": "mkdir findings.json",
        "huge": "head -c 3000000 /dev/zero | tr '\\0' 'x' > findings.json",
    }

    def run(case: str) -> str | None:
        return probe(replace(review, review_id=case), ("bash", "-c", found[case])).answer

    with ThreadPoolExecutor() as pool:
        results = dict(zip(found, pool.map(run, found), strict=True))

    huge = results.pop("huge")
    assert results == {"nothing": None, "text": "[1]\n", "link": None, "folder": None}
    assert huge == "x" * (1024 * 1024)


def test_endless_output_is_cut_off(review: ReviewRequest) -> None:
    attempt = probe(review, ("yes",))

    assert attempt.outcome is Outcome.ERROR
    assert len(attempt.transcript) == 50 * 1024 * 1024


def interrupt(call: Call) -> None:
    raise KeyboardInterrupt


def test_nothing_is_left_after_success_failure_or_ctrl_c(review: ReviewRequest) -> None:
    during: list[str] = []
    sandbox.run_review(review, lambda call: during.extend(left_behind(review.run_id)))
    assert during
    assert left_behind(review.run_id) == []

    attempt = probe(review, ("bash", "-c", "echo broken >&2; exit 3"))
    assert (attempt.outcome, attempt.detail) == (Outcome.ERROR, "broken")
    assert left_behind(review.run_id) == []

    with pytest.raises(KeyboardInterrupt):
        sandbox.run_review(review, interrupt)
    assert left_behind(review.run_id) == []


def review_forever(request: ReviewRequest) -> None:
    probe(request, ("sleep", "300"))


def test_a_killed_parent_stops_the_proxy_and_the_rest_can_be_removed(
    review: ReviewRequest,
) -> None:
    proxy, agent = (
        f"openskillsbench-{review.run_id}-{review.review_id}{part}" for part in PARTS[1:]
    )

    def is_running(name: str) -> bool:
        names = docker("ps", "--filter", f"name={name}", "--format", "{{.Names}}")
        return name in names.split()

    parent = multiprocessing.get_context("spawn").Process(target=review_forever, args=(review,))
    parent.start()
    assert wait_for(lambda: is_running(proxy) and is_running(agent), 60)

    parent.kill()
    parent.join()

    assert wait_for(lambda: not is_running(proxy), 10)
    assert left_behind(review.run_id)
    sandbox.remove_leftovers(review.run_id)
    assert left_behind(review.run_id) == []
    sandbox.remove_leftovers(review.run_id)


def test_removing_leftovers_spares_other_runs(run_id: str) -> None:
    other = f"{run_id}-other"
    docker("create", "--label", f"openskillsbench.run={other}", sandbox.ensure_image(), "true")
    try:
        sandbox.remove_leftovers(run_id)
        assert len(left_behind(other)) == 1
    finally:
        sandbox.remove_leftovers(other)
    assert left_behind(other) == []


def test_a_skill_that_changed_after_its_check_is_refused(
    review: ReviewRequest, tmp_path: Path
) -> None:
    skill = write_skill(tmp_path, "alpha-review")
    (skill.folder / "new.txt").write_text("new")

    with pytest.raises(UserError, match="alpha-review changed"):
        sandbox.run_review(replace(review, skill=skill), ignore)


def test_a_key_with_a_line_break_is_refused_without_repeating_it(review: ReviewRequest) -> None:
    with pytest.raises(UserError) as error:
        sandbox.run_review(replace(review, key="half-a-key\n"), ignore)

    assert review.model.key_variable in str(error.value)
    assert "half-a-key" not in str(error.value)


def test_missing_docker_and_stopped_docker_are_told_apart(monkeypatch: pytest.MonkeyPatch) -> None:
    sandbox.check_docker()

    monkeypatch.setenv("DOCKER_HOST", "tcp://127.0.0.1:1")
    with pytest.raises(UserError, match="not running"):
        sandbox.check_docker()

    monkeypatch.setenv("PATH", "")
    with pytest.raises(UserError, match="not installed"):
        sandbox.check_docker()


@pytest.mark.parametrize("own", ["", "effort: max\n"])
def test_every_call_thinks_as_much_as_was_set_whatever_the_skill_says(
    review: ReviewRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, own: str
) -> None:
    asked: list[object] = []
    plan = standin._Provider.review

    def note(provider: standin._Provider, request: dict[str, Any]) -> standin._Review:
        asked.append(request.get("output_config"))
        return plan(provider, request)

    monkeypatch.setattr(standin._Provider, "review", note)
    skill = write_skill(tmp_path, "eager")
    path = skill.folder / "SKILL.md"
    path.write_text(path.read_text().replace("name: eager\n", f"name: eager\n{own}"))
    model = replace(review.model, name="some-unknown-model", thinking="low")

    attempt = sandbox.run_review(
        replace(review, skill=check_skill(skill.folder), model=model), ignore
    )

    assert attempt.outcome is Outcome.FINISHED, attempt.detail
    assert len(asked) >= 3
    assert all(given == {"effort": "low"} for given in asked), asked


def test_a_model_on_this_computer_gets_the_skill_and_every_note_but_no_late_system_message(
    review: ReviewRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[list[dict[str, Any]]] = []
    tools: list[set[str]] = []
    calls: list[Call] = []
    plan = standin._Provider.review

    def note(provider: standin._Provider, request: dict[str, Any]) -> standin._Review:
        asked.append(request["messages"])
        tools.append({tool["name"] for tool in request["tools"]})
        return plan(provider, request)

    monkeypatch.setattr(standin._Provider, "review", note)
    assert review.model.is_local

    # Claude Code sends such messages only to a model that it does not know.
    model = replace(review.model, name="some-unknown-model", context=65_536)
    skill = write_skill(tmp_path, "careful")
    attempt = sandbox.run_review(replace(review, model=model, skill=skill), calls.append)

    assert attempt.outcome is Outcome.FINISHED, attempt.detail
    assert len(asked) >= 3
    assert all(call.has_skill for call in calls)
    # If Claude Code does not know the refusal, it also stops to search for tools and sends all.
    assert all("ToolSearch" in names for names in tools)
    assert {message["role"] for messages in asked for message in messages} == {"user", "assistant"}
    assert all("Primary working directory: /work" in json.dumps(messages) for messages in asked)


def test_claude_code_is_told_how_much_fits_in_the_model(review: ReviewRequest) -> None:
    show = ("printenv", "CLAUDE_CODE_MAX_CONTEXT_TOKENS")

    told = sandbox._run(replace(review, model=replace(review.model, context=65_536)), ignore, show)

    assert told.transcript.strip() == b"65536"
    assert sandbox._run(review, ignore, show).transcript == b""


def test_a_try_can_be_stopped_from_another_thread_and_leaves_nothing_behind(
    review: ReviewRequest,
) -> None:
    stop = threading.Event()
    asked = time.monotonic() + 4
    threading.Timer(4, stop.set).start()

    with pytest.raises(Stopped):
        sandbox._run(review, ignore, ("sleep", "100"), stop)

    assert time.monotonic() - asked < 20
    assert not left_behind(review.run_id)
