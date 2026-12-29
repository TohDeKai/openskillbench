"""The results page about the problems that were solved."""

from __future__ import annotations

from collections.abc import Iterator

from openskillsbench.model import Judgement, Problem, Result
from openskillsbench.page import (
    Lane,
    Row,
    answer,
    count,
    document,
    facts,
    figures,
    fold,
    how_to_read,
    in_lanes,
    loaded,
    notice,
    numbers,
    raw,
    section,
    table,
    text,
    told_to_go_on,
)
from openskillsbench.problems import TOLD_SECONDS
from openskillsbench.problems.summary import (
    WORDS,
    ProblemComparison,
    ProblemResult,
    gaps,
    problem_answer,
)
from openskillsbench.results import Gap, Review, duration, money, warnings

# With 3 runs each, 10 problems seldom show even a large difference, and 40 often show a modest one.
FEW = 10
PLENTY = 40
CALLS = {
    "more": "Solved more",
    "fewer": "Solved fewer",
    "too close to call": "Too close to call",
}


def to_html(page: ProblemComparison) -> str:
    task = f"{page.task.title}, {count(len(page.task.problems), 'problem')}"
    said = facts(page, task, "tries", _planned(page))
    parts = (_problems, _numbers, _tries, _how_to_read)
    return document(page, _answer(page), [said, *(part(page) for part in parts)])


def _planned(page: ProblemComparison) -> int:
    return sum(_is_shown(page, planned.setup) for planned in page.run.plan)


def _is_shown(page: ProblemComparison, setup: str) -> bool:
    """While the problems are being measured, only the tries without a skill are asked for."""
    return page.task.is_chosen or setup == "none"


def _shown(page: ProblemComparison) -> tuple[ProblemResult, ...]:
    return tuple(result for result in in_lanes(page) if _is_shown(page, result.setup.id))


def _answer(page: ProblemComparison) -> str:
    if not page.task.is_chosen:
        return _measured(page)
    size = len(page.task.problems)
    sentences = problem_answer(page.results, size, page.runs)
    if not sentences:
        return notice(
            "Not finished yet",
            f"{len(page.reviews)} of {_planned(page)} tries are done, so there is no conclusion "
            "yet. Go on with the comparison to do the rest.",
        )
    lanes = [
        Lane(result, f"{result.solved} of {len(result.reviews)}", "solved", "per try")
        for result in in_lanes(page)
    ]
    notes = warnings(page.results, WORDS)
    return answer(sentences[0], notes, lanes, gaps(page.results, size, page.runs), _call)


def _call(gap: Gap[ProblemResult]) -> tuple[str, str]:
    tries = count(len(gap.first.reviews), "try", "tries")
    why = f"{gap.first.solved} solved against {gap.second.solved}, of {tries} each"
    return CALLS[gap.verdict], why


def _measured(page: ProblemComparison) -> str:
    """Say which problems leave room for a skill to help."""
    none = page.results[0]
    tried = [problem.id for problem in page.task.problems if none.tries(problem.id)]
    left = [name for name in tried if none.times_solved(name) < none.tries(name)]
    said = (
        f"Without a skill, the model solved {len(tried) - len(left)} of "
        f"{count(len(tried), 'problem')} every time it tried."
    )
    if left:
        names = ", ".join(f'"{name}"' for name in left)
        said += (
            f" The other {len(left)} {'leaves' if len(left) == 1 else 'leave'} room for a skill to "
            f"help. {_advice(len(left))}To compare skills on them, type their names under "
            "“Problems, by name” in the app. With a settings file, set runs = 3 and put this line "
            "above [model]:</p>"
            f'<p class="copy"><code>problems = [{text(names)}]</code>'
        )
    return notice("Measuring the problems", said)


def _advice(left: int) -> str:
    if left < FEW:
        return "That is few, so only a very large difference between skills would show. "
    if left > PLENTY:
        return f"{PLENTY} are plenty, so you can delete some to save money. "
    return ""


def _numbers(page: ProblemComparison) -> str:
    return section("numbers", "The numbers", numbers(_shown(page), "All tries", _figures()))


def _figures() -> tuple[Row[ProblemResult], ...]:
    def per_solved(result: ProblemResult) -> str:
        return "none solved" if result.cost_per_solved is None else money(result.cost_per_solved)

    return (
        ("Cost per try", lambda r: money(r.cost_usd or 0)),
        ("Cost per problem solved", per_solved),
        ("Time per try", lambda r: duration(r.seconds or 0)),
        ("Tokens per try", lambda r: f"{r.tokens:,.0f}"),
        ("Tries where the skill loaded", loaded),
        ("Tries where it had to be told to go on", told_to_go_on),
        ("Tries that a limit stopped", lambda r: f"{r.stopped} of {len(r.reviews)}"),
    )


def _problems(page: ProblemComparison) -> str:
    shown = _shown(page)
    head = ("Problem", *(text(result.setup.label) for result in shown))
    rows = [
        (
            f"{raw(problem.title)}<br><code>{text(problem.id)}</code>",
            *(_times(result, problem) for result in shown),
        )
        for problem in page.task.problems
    ]
    body = table("Tries that solved each problem", head, rows, "three")
    return section("problems", "Which problems were solved", body)


def _times(result: ProblemResult, problem: Problem) -> str:
    tries = result.tries(problem.id)
    return f"{result.times_solved(problem.id)} of {tries}" if tries else "–"


def _tries(page: ProblemComparison) -> str:
    titles = {problem.id: problem.title for problem in page.task.problems}
    items = "".join(_try(page, review, titles[review.planned.problem]) for review in page.reviews)
    hint = f"{count(len(page.reviews), 'try', 'tries')}, with what each program did"
    body = f"""<div class="rows">{items or "<p>No try is finished yet.</p>"}</div>"""
    return fold("every", "Every try", hint, body)


def _try(page: ProblemComparison, review: Review[Judgement], title: str) -> str:
    solved = review.score.result is Result.SOLVED
    return f"""<details><summary><strong>{review.planned.number}.
{raw(title)}, {text(page.label(review))}, run {review.planned.run}</strong>
{figures(review, "Solved" if solved else "Not solved")}</summary>
<div class="inside"><p>{_what_happened(review.score)}</p>
<p>Its program is <code>solution.txt</code> under
<code>reviews/{text(review.planned.id)}</code> in the run folder.</p></div></details>"""


def _what_happened(score: Judgement) -> str:
    if score.result is Result.MISSING:
        return "It left no program."
    if score.result is Result.SOLVED:
        slowest = duration(score.slowest)
        return f"It passed all {score.tests} tests. The slowest took {slowest}."
    after = f"on test {score.passed + 1} of {score.tests}"
    if score.result is Result.WRONG:
        return f"It gave a wrong answer {after}."
    if score.result is Result.SLOW:
        return f"It was stopped {after}, because it took too long."
    said = f" The last line of its error: {raw(score.detail)}" if score.detail else ""
    return f"It crashed {after}.{said}"


def _how_to_read(page: ProblemComparison) -> str:
    key = (
        "This is one set of problems and one model. It does not show which skill is better in "
        "general.",
        "A gap counts only if chance alone would give one as big less than 1 time in 60, for "
        "setups that are equally good at every problem. Three pairs are compared, so the chance "
        "of any wrong call is under 5%.",
        "The problems are public, so the model may have seen them, or their answers, in "
        "training. That helps every setup the same way.",
    )
    return how_to_read(page, key, _more_rules())


def _more_rules() -> Iterator[str]:
    yield (
        "A program solves a problem only if it passes every test, and most of the tests are "
        "hidden. The agent is told to stay "
        f"under {TOLD_SECONDS} seconds for each test, and the judge allows a little more."
    )
    yield (
        "Many of the published tests are smaller than the contest’s own, so a program that is too "
        "slow for the contest can pass here."
    )
