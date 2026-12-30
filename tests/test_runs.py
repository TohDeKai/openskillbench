import json
import os
import signal
import subprocess
import sys
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from openskillsbench import alone, runs
from openskillsbench.model import (
    Assignment,
    Attempt,
    Call,
    Limits,
    Model,
    Outcome,
    Place,
    Planted,
    Prices,
    Problem,
    ProblemSet,
    ReviewRequest,
    RunReview,
    Settings,
    Skill,
    Task,
    Usage,
    UserError,
)
from openskillsbench.results import make_setups

KEY = "fake-key-123"
IMAGE = "sha256:1"


def make_task(folder: Path) -> Task:
    bugs = tuple(
        Planted(f"bug-{n}", f"Bug number {n}", "why", (Place("shop.py", n * 20, n * 20 + 1),))
        for n in range(1, 7)
    )
    look_alike = Planted("safe", "Rounding that is safe", "why", (Place("safe.py", 5, 6),))
    return Task("shop", "Refunds", folder, "Review it.", bugs, (look_alike,), "task-1")


def make_order(tmp_path: Path, runs_each: int = 2, **limits: float) -> runs.Order:
    skills = []
    for name in ("careful", "quick"):
        folder = tmp_path / "source" / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "SKILL.md").write_text(f"---\nname: {name}\n---\nLook hard.\n")
        skills.append(Skill(name, folder, f"print-{name}"))
    prices = Prices(0.3, 0.3, 0.006, 1.2)
    caps = {"total_usd": 5.0, "review_usd": 0.5, "review_minutes": 15.0, **limits}
    settings = Settings(
        skills=(skills[0].folder, skills[1].folder),
        model=Model("https://example.com", "flash", "SOME_KEY", "x-api-key", prices),
        limits=Limits(**caps),
        runs=runs_each,
        task="shop",
    )
    setups = make_setups((skills[0], skills[1]))
    return runs.Order(settings, setups, make_task(tmp_path), "2.1.352", False)


def finding(bug: int, problem: str = "wrong") -> dict[str, object]:
    return {"file": "shop.py", "line": bug * 20, "problem": problem}


class Reviewer:
    def __init__(self, *attempts: Attempt, cost: float = 0.1, has_skill: bool = False) -> None:
        self.attempts = list(attempts)
        self.cost = cost
        self.has_skill = has_skill
        self.requests: list[ReviewRequest] = []

    def __call__(self, request: ReviewRequest, on_call: Callable[[Call], None]) -> Attempt:
        self.requests.append(request)
        on_call(Call("flash", 200, Usage(10, 20, 30, 40), self.cost, self.has_skill))
        return self.attempts.pop(0) if self.attempts else done()


def done(
    answer: str | None = "[]", transcript: bytes = b"{}\n", told_to_go_on: bool = False
) -> Attempt:
    return Attempt(Outcome.FINISHED, 90.0, transcript, answer, told_to_go_on=told_to_go_on)


def stopped(outcome: Outcome, detail: str = "") -> Attempt:
    return Attempt(outcome, 60.0, b"", None, detail)


def start(tmp_path: Path, order: runs.Order) -> runs.Run:
    return runs.create_run(tmp_path / "runs", order, IMAGE, KEY)


def carry_out(run: runs.Run, reviewer: Reviewer) -> list[runs.SavedReview]:
    return list(runs.carry_out(run, make_work(run, reviewer)))


def make_work(run: runs.Run, reviewer: RunReview) -> runs.Work:
    given = Assignment("Review it.", run.folder, "findings.json")
    return runs.Work(lambda planned: given, run.settings.model, KEY, reviewer)


def test_every_problem_is_tried_by_every_setup_in_a_mixed_order(tmp_path: Path) -> None:
    problems = tuple(Problem(f"p{n}", f"Problem {n}", "", "", "", (), ()) for n in range(3))
    chosen = ProblemSet("set", "Some problems", problems, True, "set-1")
    order = replace(make_order(tmp_path), task=chosen)
    order = replace(order, settings=replace(order.settings, problems=("p0", "p1", "p2")))
    run = start(tmp_path, order)

    saved = carry_out(run, Reviewer())

    tries = Counter((it.planned.problem, it.planned.setup) for it in saved)
    assert tries == {(p.id, setup): 2 for p in problems for setup in ("none", "a", "b")}
    assert [it.planned.problem for it in saved] != sorted(it.planned.problem for it in saved)
    first = saved[0].planned
    assert first.id == f"001-{first.problem}-{first.setup}-{first.run}"
    assert runs.load_run(run.folder) == run


def test_every_setup_is_reviewed_the_same_number_of_times_in_a_mixed_order(tmp_path: Path) -> None:
    order = make_order(tmp_path, runs_each=5)
    run = start(tmp_path, order)

    saved = carry_out(run, Reviewer())

    assert Counter(review.planned.setup for review in saved) == {"none": 5, "a": 5, "b": 5}
    setups = [review.planned.setup for review in saved]
    assert setups != sorted(setups)
    assert runs.saved_reviews(runs.load_run(run.folder)) == tuple(saved)
    assert runs.make_plan(order) == run.plan


def test_each_setup_gets_only_its_own_skill_from_the_copy_made_at_the_start(tmp_path: Path) -> None:
    order = make_order(tmp_path, runs_each=1)
    run = start(tmp_path, order)
    (tmp_path / "source" / "careful" / "SKILL.md").write_text("changed later")
    reviewer = Reviewer()

    carry_out(run, reviewer)

    seen = {request.review_id[3:]: request.skill for request in reviewer.requests}
    assert seen["none-1"] is None
    assert {seen["a-1"].name, seen["b-1"].name} == {"careful", "quick"}
    assert "Look hard" in (seen["a-1"].folder / "SKILL.md").read_text()
    assert run.folder in seen["a-1"].folder.parents


def test_a_finished_run_is_not_continued_but_an_unfinished_one_is(tmp_path: Path) -> None:
    order = make_order(tmp_path, runs_each=1)
    root = tmp_path / "runs"
    assert runs.find_unfinished(root, order) is None
    run = start(tmp_path, order)

    assert runs.find_unfinished(root, order) == run
    carry_out(run, Reviewer())
    assert runs.find_unfinished(root, order) is None
    again = start(tmp_path, order)
    assert again.folder != run.folder
    assert runs.find_unfinished(root, order) == again


def test_the_reviews_without_a_skill_can_run_first_and_are_not_repeated(tmp_path: Path) -> None:
    run = start(tmp_path, make_order(tmp_path, runs_each=2))
    work = make_work(run, Reviewer())

    first = list(runs.carry_out(run, work, only="none"))
    rest = carry_out(run, Reviewer())

    assert [review.planned.setup for review in first] == ["none", "none"]
    assert Counter(review.planned.setup for review in rest) == {"a": 2, "b": 2}


def test_limits_and_prices_can_change_during_a_run_but_nothing_else_can(tmp_path: Path) -> None:
    order = make_order(tmp_path)
    run = start(tmp_path, order)
    root, settings = tmp_path / "runs", order.settings
    new_prices = replace(settings.model.prices, output=9.0)
    raised = replace(
        settings,
        limits=replace(settings.limits, total_usd=50.0),
        model=replace(settings.model, prices=new_prices),
    )

    assert runs.find_unfinished(root, replace(order, settings=raised)) == run
    renewed = runs.renew(run, replace(order, settings=raised), IMAGE, KEY)
    assert runs.load_run(run.folder) == renewed
    assert renewed.settings.limits.total_usd == 50.0
    assert renewed.prices_used == (settings.model.prices, new_prices)

    other_model = replace(settings, model=replace(settings.model, name="other"))
    less_thinking = replace(settings, model=replace(settings.model, thinking="low"))
    different = (
        replace(order, settings=replace(settings, runs=3)),
        replace(order, settings=other_model),
        replace(order, settings=less_thinking),
        replace(order, task=replace(order.task, fingerprint="task-2")),
        replace(order, claude_code="2.2.0"),
        replace(order, stand_in=True),
        replace(order, setups=order.setups[::-1]),
    )
    assert [runs.find_unfinished(root, other) for other in different] == [None] * len(different)


CHILD = """
import sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from test_runs import Reviewer, make_work
from openskillsbench import runs
run = runs.load_run(Path(sys.argv[2]))
hang_at = int(sys.argv[3])
class Slow(Reviewer):
    def __call__(self, request, on_call):
        attempt = super().__call__(request, on_call)
        print(request.review_id, flush=True)
        if len(self.requests) == hang_at:
            time.sleep(60)
        return attempt
with runs.hold(run):
    work = make_work(run, Slow())
    list(runs.carry_out(run, work))
"""


def spawn(run: runs.Run, hang_at: int) -> subprocess.Popen[str]:
    here = str(Path(__file__).parent)
    command = [sys.executable, "-c", CHILD, here, str(run.folder), str(hang_at)]
    return subprocess.Popen(command, stdout=subprocess.PIPE, text=True)


def test_a_killed_run_goes_on_without_repeating_or_forgetting_anything(tmp_path: Path) -> None:
    order = make_order(tmp_path)
    run = start(tmp_path, order)
    child = spawn(run, hang_at=3)
    assert child.stdout
    started = [child.stdout.readline().strip() for _ in range(3)]
    with pytest.raises(UserError), runs.hold(run):
        pass
    os.kill(child.pid, signal.SIGKILL)
    child.wait()
    child.stdout.close()

    found = runs.find_unfinished(tmp_path / "runs", order)
    assert found
    before = {review.planned.id for review in runs.saved_reviews(found)}
    assert before == set(started[:2])
    assert runs.spent(found) == pytest.approx(0.3)
    reviewer = Reviewer()
    with runs.hold(found):
        carry_out(found, reviewer)

    repeated = [request.review_id for request in reviewer.requests]
    assert repeated == [planned.id for planned in run.plan[2:]]
    assert runs.spent(found) == pytest.approx(0.7)
    redone = next(r for r in runs.saved_reviews(found) if r.planned.id == started[2])
    assert redone.folder.name == "attempt-2"


def test_a_call_cut_short_by_a_crash_is_skipped(tmp_path: Path) -> None:
    run = start(tmp_path, make_order(tmp_path, runs_each=1))
    saved = carry_out(run, Reviewer())
    with (saved[0].folder / "calls.jsonl").open("a") as file:
        file.write('{"asked_for": "fla')

    assert len(runs.read_calls(saved[0].folder)) == 1
    assert runs.spent(run) == pytest.approx(0.3)


def test_a_damaged_call_in_the_middle_is_an_error_because_its_cost_is_unknown(
    tmp_path: Path,
) -> None:
    run = start(tmp_path, make_order(tmp_path, runs_each=1))
    saved = carry_out(run, Reviewer())
    calls = saved[0].folder / "calls.jsonl"
    calls.write_bytes(b'{"asked_for": "fla\n' + calls.read_bytes())

    with pytest.raises(UserError, match=r"calls\.jsonl is damaged"):
        runs.spent(run)


def test_the_total_limit_cuts_the_last_review_short_and_raising_it_goes_on(tmp_path: Path) -> None:
    order = make_order(tmp_path, runs_each=1, total_usd=0.5, review_usd=0.4)
    run = start(tmp_path, order)
    reviewer = Reviewer(done(), stopped(Outcome.SPENDING_LIMIT), cost=0.3)

    with pytest.raises(UserError, match=r"\$0\.50 is reached, with 1 finished") as said:
        carry_out(run, reviewer)

    assert f"uv run openskillsbench report {run.folder}" in str(said.value)
    assert [r.budget_usd for r in reviewer.requests] == pytest.approx([0.4, 0.2])
    assert len(runs.saved_reviews(run)) == 1
    unspent = Reviewer()
    with pytest.raises(UserError):
        carry_out(run, unspent)
    assert unspent.requests == []

    limits = replace(order.settings.limits, total_usd=5.0)
    raised = replace(order, settings=replace(order.settings, limits=limits))
    carry_out(runs.renew(run, raised, IMAGE, KEY), unspent)
    assert [request.budget_usd for request in unspent.requests] == [0.4, 0.4]
    assert len(runs.saved_reviews(run)) == 3


@pytest.mark.parametrize("outcome", [Outcome.SPENDING_LIMIT, Outcome.TIME_LIMIT])
def test_a_review_stopped_at_its_own_full_limit_counts_as_finished(
    tmp_path: Path, outcome: Outcome
) -> None:
    run = start(tmp_path, make_order(tmp_path, runs_each=1))
    reviewer = Reviewer(stopped(outcome))

    saved = carry_out(run, reviewer)

    assert len(reviewer.requests) == 3
    assert saved[0].outcome is outcome


def test_a_failed_review_is_tried_once_more_and_both_tries_are_paid_for(tmp_path: Path) -> None:
    run = start(tmp_path, make_order(tmp_path, runs_each=1))
    reviewer = Reviewer(stopped(Outcome.ERROR, "The provider answered 500"))

    saved = carry_out(run, reviewer)

    assert len(saved) == 3
    assert len(reviewer.requests) == 4
    assert runs.spent(run) == pytest.approx(0.4)


def test_two_failures_stop_the_run_with_the_reason_but_never_the_key(tmp_path: Path) -> None:
    run = start(tmp_path, make_order(tmp_path, runs_each=1))
    reviewer = Reviewer(*[stopped(Outcome.ERROR, f"Answered 401: \x1b[31m{KEY} is bad")] * 2)

    with pytest.raises(UserError, match="Answered 401") as error:
        carry_out(run, reviewer)

    assert KEY not in str(error.value)
    assert "\x1b" not in str(error.value)
    assert len(reviewer.requests) == 2
    assert runs.saved_reviews(run) == ()


@pytest.mark.parametrize(
    "attempt", [done(answer=f'["{KEY}"]'), done(transcript=f"token {KEY}".encode())]
)
def test_nothing_that_holds_the_key_is_written(tmp_path: Path, attempt: Attempt) -> None:
    run = start(tmp_path, make_order(tmp_path, runs_each=1))

    with pytest.raises(UserError, match="API key"):
        carry_out(run, Reviewer(attempt))

    assert runs.saved_reviews(run) == ()
    assert not [f for f in run.folder.rglob("*") if f.is_file() and KEY in f.read_text()]
    assert len(carry_out(run, Reviewer())) == 3


def test_a_skill_that_holds_the_key_is_not_copied(tmp_path: Path) -> None:
    order = make_order(tmp_path)
    (tmp_path / "source" / "quick" / "notes.txt").write_text(f"use {KEY}")

    with pytest.raises(UserError, match=r"notes\.txt"):
        start(tmp_path, order)

    assert not (tmp_path / "runs").exists()


@pytest.mark.parametrize("content", [None, "not json", "[]", "{}", '{"schema": 99}'])
def test_a_folder_that_is_not_a_run_is_refused(tmp_path: Path, content: str | None) -> None:
    if content is not None:
        (tmp_path / "run.json").write_text(content)

    with pytest.raises(UserError):
        runs.load_run(tmp_path)


def test_run_json_records_what_was_compared_and_no_key(tmp_path: Path) -> None:
    run = start(tmp_path, make_order(tmp_path))

    text = (run.folder / "run.json").read_text()
    data = json.loads(text)

    assert KEY not in text
    assert data["settings"]["model"]["key_variable"] == "SOME_KEY"
    assert [s["label"] for s in data["setups"]] == ["No skill", "careful", "quick"]
    assert data["setups"][1]["skill"]["fingerprint"] == "print-careful"
    assert (data["claude_code"], data["image_ids"], len(data["plan"])) == ("2.1.352", [IMAGE], 6)


def test_a_limit_too_low_for_one_call_stops_the_run_instead_of_scoring_zero(
    tmp_path: Path,
) -> None:
    order = make_order(tmp_path, review_usd=0.01)
    run = start(tmp_path, order)

    def refused(request: ReviewRequest, on_call: Callable[[Call], None]) -> Attempt:
        on_call(Call("flash", 429, Usage(), 0.0))
        return stopped(Outcome.SPENDING_LIMIT)

    work = make_work(run, refused)
    with pytest.raises(UserError, match=r"\$0\.01.*per_review"):
        list(runs.carry_out(run, work))

    assert runs.saved_reviews(run) == ()
    raised = replace(order.settings, limits=replace(order.settings.limits, review_usd=0.5))
    assert runs.find_unfinished(tmp_path / "runs", replace(order, settings=raised)) == run


def test_every_setup_is_told_in_the_same_words_that_nobody_can_answer(tmp_path: Path) -> None:
    run = start(tmp_path, make_order(tmp_path, runs_each=1))
    reviewer = Reviewer()

    carry_out(run, reviewer)

    assert {it.skill and it.skill.name for it in reviewer.requests} == {None, "careful", "quick"}
    assert {it.prompt for it in reviewer.requests} == {f"Review it.\n\n{alone.NOBODY}\n"}


def test_it_is_saved_whether_the_agent_was_told_to_go_on(tmp_path: Path) -> None:
    run = start(tmp_path, make_order(tmp_path, runs_each=1))

    saved = carry_out(run, Reviewer(done(told_to_go_on=True)))

    assert [it.told_to_go_on for it in saved] == [True, False, False]
    assert runs.saved_reviews(run) == tuple(saved)


def forget_the_reply(run: runs.Run) -> None:
    """Make the saved reviews look like those from before there was a reply."""
    for file in run.folder.glob("reviews/*/review.json"):
        data = json.loads(file.read_text())
        del data["told_to_go_on"]
        file.write_text(json.dumps(data))


def test_a_review_from_before_there_was_a_reply_does_not_claim_to_know(tmp_path: Path) -> None:
    run = start(tmp_path, make_order(tmp_path, runs_each=1))
    first = carry_out(run, Reviewer())[0]
    forget_the_reply(run)

    assert runs.saved_reviews(run)[0] == replace(first, told_to_go_on=None)


def test_a_run_does_not_go_on_under_other_words(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    order = make_order(tmp_path)
    run = start(tmp_path, order)
    assert runs.find_unfinished(tmp_path / "runs", order) == run

    monkeypatch.setattr(alone, "NOBODY", "Somebody can answer.")

    assert runs.find_unfinished(tmp_path / "runs", order) is None


def test_a_run_from_before_thinking_could_be_set_still_goes_on(tmp_path: Path) -> None:
    order = make_order(tmp_path)
    run = start(tmp_path, order)
    file = run.folder / "run.json"
    data = json.loads(file.read_text())
    del data["settings"]["model"]["thinking"]
    file.write_text(json.dumps(data))

    assert runs.find_unfinished(tmp_path / "runs", order) == run


def test_a_run_from_before_the_context_could_be_set_still_loads(tmp_path: Path) -> None:
    order = make_order(tmp_path)
    run = start(tmp_path, order)
    file = run.folder / "run.json"
    data = json.loads(file.read_bytes())
    del data["settings"]["model"]["context"]
    file.write_text(json.dumps(data))

    assert runs.load_run(run.folder).settings.model.context is None
    assert runs.find_unfinished(tmp_path / "runs", order) is not None


def test_another_context_is_another_comparison(tmp_path: Path) -> None:
    order = make_order(tmp_path)
    small = replace(order.settings, model=replace(order.settings.model, context=65_536))

    assert runs.identity(order) != runs.identity(replace(order, settings=small))


def test_the_thinking_that_was_set_is_kept_with_the_run(tmp_path: Path) -> None:
    order = make_order(tmp_path)
    less = replace(order.settings, model=replace(order.settings.model, thinking="low"))

    run = start(tmp_path, replace(order, settings=less))

    assert runs.load_run(run.folder).settings.model.thinking == "low"
