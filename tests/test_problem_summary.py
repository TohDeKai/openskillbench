import random
from math import comb
from pathlib import Path

import pytest

from openskillsbench.model import (
    Call,
    Judgement,
    Outcome,
    PlannedReview,
    Problem,
    Result,
    SetupId,
    Skill,
    Usage,
)
from openskillsbench.problems.summary import (
    CLEAR_CHANCE,
    ProblemResult,
    by_setup,
    can_be_clear,
    chance_alone,
    gaps,
    problem_answer,
)
from openskillsbench.results import Review, make_setups

SETUPS = make_setups(
    (Skill("careful", Path("/skills/careful"), "1"), Skill("quick", Path("/skills/quick"), "2"))
)
PROBLEMS = tuple(Problem(f"p{n}", f"Problem {n}", "", "", "", (), ()) for n in range(10))


def tried(setup: SetupId, problem: int, solved: bool, run: int = 1, cost: float = 0.04) -> Review:
    result = Result.SOLVED if solved else Result.WRONG
    call = Call("flash", 200, Usage(1, 2, 3, 4), cost, True)
    planned = PlannedReview(1, setup, run, f"p{problem}")
    score = Judgement(result, 0, 5, 0.1, "")
    return Review(planned, Outcome.FINISHED, 60.0, (call,), score, ())


def results(none: int, a: int, b: int) -> tuple[ProblemResult, ...]:
    """One run of ten problems, where each setup solves the first so many."""
    sides: tuple[tuple[SetupId, int], ...] = (("none", none), ("a", a), ("b", b))
    return by_setup(SETUPS, [tried(s, n, n < most) for s, most in sides for n in range(10)])


def test_the_numbers_of_a_setup() -> None:
    done = [tried("a", 1, True, run) for run in (1, 2)] + [
        tried("a", 2, True),
        tried("a", 3, False),
    ]

    _, a, b = by_setup(SETUPS, done)

    assert (a.solved, a.times_solved("p1"), a.times_solved("p3")) == (3, 2, 0)
    assert (a.tries("p1"), a.tries("p9")) == (2, 0)
    assert a.cost_per_solved == pytest.approx(0.16 / 3)
    assert b.cost_per_solved is None


@pytest.mark.parametrize(
    ("pairs", "runs", "chance"),
    [
        ([(1, 0)] * 7, 1, 2 / 2**7),
        ([(1, 0)] * 7 + [(0, 1)], 1, 2 * (comb(8, 0) + comb(8, 1)) / 2**8),
        ([(1, 1), (0, 0)] * 20, 1, 1.0),
        ([(3, 0)], 3, 2 / comb(6, 3)),
        ([(3, 0), (3, 0)], 3, 2 / comb(6, 3) ** 2),
    ],
)
def test_the_chance_is_exact(pairs: list[tuple[int, int]], runs: int, chance: float) -> None:
    assert chance_alone(pairs, runs) == pytest.approx(chance)


def test_equal_setups_are_seldom_called_different() -> None:
    chance = random.Random(4)  # noqa: S311
    odds = [chance.random() for _ in range(15)]

    def solved() -> list[int]:
        return [sum(chance.random() < p for _ in range(3)) for p in odds]

    wrong = sum(
        chance_alone(list(zip(solved(), solved(), strict=True)), 3) < CLEAR_CHANCE
        for _ in range(2000)
    )

    assert wrong / 2000 < 0.03


def test_a_comparison_that_could_never_be_clear_is_known_before_it_starts() -> None:
    assert not can_be_clear(problems=6, runs=1)
    assert can_be_clear(problems=7, runs=1)
    assert can_be_clear(problems=2, runs=3)


def test_the_answer_needs_a_clear_gap() -> None:
    a_none, b_none, a_b = gaps(results(2, 9, 3), 10, 1)

    assert (a_none.verdict, a_none.difference) == ("more", 7)
    assert b_none.verdict == a_b.verdict == "too close to call"
    assert problem_answer(results(2, 9, 3), 10, 1) == (
        "On these problems, careful solved more problems than no skill.",
        "Per problem, careful cost the same as no skill; quick cost the same as no skill.",
        "On problems solved, quick and no skill are too close to call, "
        "and so are careful and quick.",
    )
    assert "careful and quick each solved fewer" in problem_answer(results(9, 1, 2), 10, 1)[0]


def test_nothing_is_concluded_while_a_problem_is_missing() -> None:
    assert gaps(results(2, 9, 3), 11, 1) == ()
    assert problem_answer(results(2, 9, 3), 11, 1) == ()
