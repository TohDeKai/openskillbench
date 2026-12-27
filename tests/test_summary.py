import json
from pathlib import Path

import pytest

from openskillsbench.model import (
    Call,
    Finding,
    Match,
    Outcome,
    PlannedReview,
    Score,
    Setup,
    SetupId,
    Skill,
    Unmatched,
    Usage,
)
from openskillsbench.summary import (
    Review,
    SetupResult,
    SkillUse,
    answer,
    by_setup,
    gaps,
    make_setups,
    money,
    skill_use,
    warnings,
)

CAREFUL = Skill("careful", Path("/skills/careful"), "1")
QUICK = Skill("quick", Path("/skills/quick"), "2")
SETUPS = make_setups((CAREFUL, QUICK))


def review(
    setup: SetupId,
    bugs: int,
    false_alarms: int = 0,
    cost: float = 0.04,
    loaded: bool = True,
    outcome: Outcome = Outcome.FINISHED,
) -> Review:
    spot = Finding("a.py", 1, "x")
    score = Score(
        tuple(Match(spot, f"bug-{n}") for n in range(bugs)),
        (Unmatched(spot, None),) * false_alarms,
        True,
    )
    calls = (Call("flash", 200, Usage(1, 2, 3, 4), cost / 2),) * 2
    return Review(PlannedReview(1, setup, 1), outcome, 120.0, calls, score, SkillUse(loaded, ()))


def results(none: list[int], a: list[int], b: list[int]) -> tuple[SetupResult, ...]:
    sides: tuple[tuple[SetupId, list[int]], ...] = (("none", none), ("a", a), ("b", b))
    return by_setup(SETUPS, [review(setup, bugs) for setup, each in sides for bugs in each])


def test_the_numbers_of_a_setup() -> None:
    reviews = [review("a", 4, 1, 0.06), review("a", 5, 2, 0.08), review("none", 1, 0, 0.01)]

    _, a, b = by_setup(SETUPS, reviews)

    assert a.bugs == (4, 5)
    assert a.bugs_per_review == 4.5
    assert a.false_alarms == 1.5
    assert a.cost_usd == pytest.approx(0.07)
    assert a.cost_per_bug == pytest.approx(0.14 / 9)
    assert (a.seconds, a.tokens) == (120.0, 20.0)
    assert (a.found("bug-4"), a.found("bug-0")) == (1, 2)
    assert (b.bugs_per_review, b.cost_usd) == (None, None)


def test_there_is_no_cost_per_bug_when_no_bug_was_found() -> None:
    assert results([0, 0], [1, 1], [0, 0])[0].cost_per_bug is None


@pytest.mark.parametrize(
    ("a", "verdict"),
    [
        ([4, 4], "more"),
        ([4, 3], "more"),
        ([3, 3], "too close to call"),
        ([1, 0], "fewer"),
        ([1, 1], "too close to call"),
    ],
)
def test_a_gap_counts_from_one_and_a_half_bugs(a: list[int], verdict: str) -> None:
    assert gaps(results([2, 2], a, [2, 2]), 2)[0].verdict == verdict


@pytest.mark.parametrize(
    ("none", "a", "b", "says"),
    [
        (3, 5, 3, "careful found more bugs than quick or no skill"),
        (1, 3, 5, "quick found more bugs than careful or no skill, and careful found more bugs"),
        (1, 4, 4, "careful and quick each found more bugs than no skill"),
        (4, 1, 1, "careful and quick each found fewer bugs than no skill"),
        (3, 3, 1, "careful found more bugs than quick, and quick found fewer bugs than no skill"),
        (3, 3, 3, "careful, quick and no skill are too close to call"),
    ],
)
def test_the_answer_says_who_found_more(none: int, a: int, b: int, says: str) -> None:
    sentences = answer(results([none] * 2, [a] * 2, [b] * 2), 2)

    assert says in sentences[0]
    assert "no skill found more" not in " ".join(sentences)
    assert "cost the same as no skill" in sentences[1]
    assert len(sentences) <= 3


def test_the_answer_names_every_pair_that_is_too_close() -> None:
    sentences = answer(results([2, 2], [4, 4], [3, 3]), 2)

    assert sentences[0] == "On this task, careful found more bugs than no skill."
    assert sentences[2] == (
        "On bugs found, quick and no skill are too close to call, and so are careful and quick."
    )


def test_the_answer_gives_cost_and_false_alarms_against_no_skill() -> None:
    found = by_setup(
        SETUPS,
        [review("none", 2, 1, 0.04), review("a", 5, 3, 0.07), review("b", 2, 0, 0.03)],
    )

    assert answer(found, 1)[1] == (
        "Per review, careful cost $0.030 more than no skill and raised more false alarms "
        "(3.0 against 1.0); quick cost $0.010 less than no skill and raised fewer false alarms "
        "(0.0 against 1.0)."
    )


def test_nothing_is_concluded_while_a_review_is_missing() -> None:
    found = results([2, 2], [5, 5], [2])

    assert answer(found, 2) == ()
    assert gaps(found, 2) == ()


def test_it_warns_when_a_skill_loaded_in_fewer_than_four_of_five_runs() -> None:
    def loaded(times: int) -> tuple[str, ...]:
        done = [review("a", 1, loaded=n < times) for n in range(5)]
        return warnings(by_setup(SETUPS, done)[:2])

    assert loaded(5) == loaded(4) == ()
    assert "partly the no-skill result" in loaded(3)[0]
    assert "so its result is the no-skill result" in loaded(0)[0]


def test_it_warns_when_a_limit_stopped_a_review() -> None:
    done = [review("none", 1), review("none", 1, outcome=Outcome.TIME_LIMIT)]

    assert "stopped 1 of 2 reviews" in warnings(by_setup(SETUPS, done))[0]


def line(tool: str, **given: object) -> bytes:
    block = {"type": "tool_use", "name": tool, "input": given}
    return json.dumps({"type": "assistant", "message": {"content": [block]}}).encode()


INIT = json.dumps(
    {"type": "system", "subtype": "init", "skills": ["careful", "code-review"]}
).encode()
HOME = "/home/node/.claude/skills"


@pytest.mark.parametrize(
    ("event", "loaded"),
    [
        (line("Skill", skill="careful"), True),
        (line("Read", file_path=f"{HOME}/careful/SKILL.md"), True),
        (line("Bash", command=f"cat {HOME}/careful/SKILL.md"), True),
        (line("Bash", command=f"cd {HOME}/careful && cat SKILL.md"), True),
        (line("Skill", skill="code-review"), False),
        (line("Read", file_path=f"{HOME}/careful-too/SKILL.md"), False),
        (line("Read", file_path="/work/careful.py"), False),
        (line("Grep", pattern="skills/careful/SKILL.md"), False),
    ],
)
def test_when_a_skill_counts_as_loaded(event: bytes, loaded: bool) -> None:
    assert skill_use([INIT, event], CAREFUL).loaded is loaded


def test_built_in_skills_are_the_offered_ones_that_are_not_the_users_own() -> None:
    lines = [INIT, *(line("Skill", skill=name) for name in ("code-review", "careful", "made-up"))]

    assert skill_use(lines, CAREFUL).built_in == ("code-review",)
    assert skill_use(lines, None) == SkillUse(False, ("careful", "code-review"))


def test_a_hostile_transcript_is_skipped_line_by_line() -> None:
    junk = [
        b"\xff\xfe",
        b"[" * 100_000,
        b"null",
        b"[1]",
        b'{"message": 3}',
        b'{"message": {"content": "text"}}',
        b'{"message": {"content": [1, {"type": "tool_use"}]}}',
        line("Skill", skill=[]),
        b'{"subtype": "init", "skills": [{}]}',
    ]

    assert skill_use(junk, CAREFUL) == SkillUse(False, ())
    assert skill_use([*junk, line("Skill", skill="careful")], CAREFUL).loaded


@pytest.mark.parametrize(
    ("first", "second", "labels"),
    [
        ("/x/careful", "/x/quick", ("one", "two")),
        ("/x/old/review", "/x/new/review", ("same (old)", "same (new)")),
        ("/x/v1", "/x/v2", ("same (v1)", "same (v2)")),
        ("/x/s/review", "/y/s/review", ("same (A)", "same (B)")),
    ],
)
def test_labels_tell_two_skills_apart(first: str, second: str, labels: tuple[str, str]) -> None:
    names = labels if labels[0] == "one" else ("same", "same")

    setups: tuple[Setup, ...] = make_setups(
        (Skill(names[0], Path(first), "1"), Skill(names[1], Path(second), "2"))
    )

    assert tuple(setup.label for setup in setups) == ("No skill", *labels)


@pytest.mark.parametrize(
    ("dollars", "shown"),
    [(0, "$0"), (0.0144, "$0.014"), (0.04, "$0.040"), (0.5, "$0.50"), (1234.5, "$1,234.50")],
)
def test_money(dollars: float, shown: str) -> None:
    assert money(dollars) == shown
