"""The results page about the problems that were solved."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from openskillsbench.model import Judgement, Problem, Result
from openskillsbench.page import (
    answer,
    count,
    document,
    figures,
    how_to_read,
    notice,
    raw,
    spent,
    table,
    text,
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
    "more": ("good", "Solved more"),
    "fewer": ("bad", "Solved fewer"),
    "too close to call": ("open", "Too close to call"),
}


def to_html(page: ProblemComparison) -> str:
    parts = (_answer, _numbers, _problems, _tries, _how_to_read)
    return document(page, _intro(page), (part(page) for part in parts))


def _intro(page: ProblemComparison) -> str:
    return (
        f"Task: {text(page.task.title)}, {count(len(page.task.problems), 'problem')}. "
        f"Model: {text(page.run.settings.model.name)}. "
        f"{_done(page)}, started {text(page.run.created[:10])}. "
        f"{spent(page)}, including tries that did not finish."
    )


def _done(page: ProblemComparison) -> str:
    planned = [planned for planned in page.run.plan if _is_shown(page, planned.setup)]
    return f"{len(page.reviews)} of {len(planned)} tries done on this run"


def _is_shown(page: ProblemComparison, setup: str) -> bool:
    """While the problems are being measured, only the tries without a skill are asked for."""
    return page.task.is_chosen or setup == "none"


def _shown(page: ProblemComparison) -> tuple[ProblemResult, ...]:
    return tuple(result for result in page.results if _is_shown(page, result.setup.id))


def _answer(page: ProblemComparison) -> str:
    if not page.task.is_chosen:
        return _measured(page)
    size = len(page.task.problems)
    sentences = problem_answer(page.results, size, page.runs)
    if not sentences:
        return notice(
            "Not finished yet",
            f"{_done(page)}, so there is no conclusion yet. Run the same command again to do the "
            "rest.",
        )
    rows = "".join(_call(gap) for gap in gaps(page.results, size, page.runs))
    return answer(sentences, warnings(page.results, WORDS), rows, "Problems solved")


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
            f" The other {len(left)} leave room for a skill to help. {_advice(len(left))}To "
            "compare skills on them, set runs = 3 in your settings file and put this line above "
            "[model]:</p>"
            f'<p class="copy"><code>problems = [{text(names)}]</code>'
        )
    return notice("Measuring the problems", said)


def _advice(left: int) -> str:
    if left < FEW:
        return "That is few, so only a very large difference between skills would show. "
    if left > PLENTY:
        return f"{PLENTY} are plenty, so you can delete some to save money. "
    return ""


def _call(gap: Gap[ProblemResult]) -> str:
    colour, words = CALLS[gap.verdict]
    extra = gap.first.solved - gap.second.solved
    return f"""<li class="row"><p><strong>{text(gap.first.setup.label)}</strong>
against {text(gap.second.name)}</p>
<p class="muted">{gap.first.solved} solved against {gap.second.solved},
of {count(len(gap.first.reviews), "try", "tries")} each</p>
<p class="big">{f"{extra:+d}" if extra else "0"}</p>
<p class="call {colour}"><strong>{words}</strong></p></li>"""


def _numbers(page: ProblemComparison) -> str:
    shown = _shown(page)
    head = ("All tries", *(text(result.setup.label) for result in shown))
    rows = [
        (label, *(show(result) if result.reviews else "–" for result in shown))
        for label, show in _figures()
    ]
    return f"""<section aria-labelledby="numbers"><h2 id="numbers">The numbers</h2>
<div class="panel">{table("Effectiveness and cost for each setup", head, rows, "three")}</div>
</section>"""


def _figures() -> tuple[tuple[str, Any], ...]:
    def per_solved(result: ProblemResult) -> str:
        return "none solved" if result.cost_per_solved is None else money(result.cost_per_solved)

    def loaded(result: ProblemResult) -> str:
        return f"{result.loaded} of {len(result.reviews)}" if result.setup.skill else "–"

    return (
        (
            "<b>Effectiveness:</b> solved, out of all tries",
            lambda r: f'<span class="big">{r.solved}</span> of {len(r.reviews)}',
        ),
        ("Tries where the skill loaded", loaded),
        ("Tries that a limit stopped", lambda r: f"{r.stopped}"),
        ("<b>Cost</b> per try", lambda r: f'<span class="big">{money(r.cost_usd)}</span>'),
        ("Cost per problem solved", per_solved),
        ("Time per try", lambda r: duration(r.seconds)),
        ("Tokens per try", lambda r: f"{r.tokens:,.0f}"),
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
    return f"""<section aria-labelledby="problems"><h2 id="problems">Which problems were solved</h2>
<div class="panel">{table("Tries that solved each problem", head, rows, "three")}</div>
</section>"""


def _times(result: ProblemResult, problem: Problem) -> str:
    tries = result.tries(problem.id)
    return f"{result.times_solved(problem.id)} of {tries}" if tries else "–"


def _tries(page: ProblemComparison) -> str:
    titles = {problem.id: problem.title for problem in page.task.problems}
    items = "".join(_try(page, review, titles[review.planned.problem]) for review in page.reviews)
    return f"""<section aria-labelledby="every"><h2 id="every">Every try</h2>
<p class="say">In the order they ran. Open one to see how its program did.</p>
<div class="rows">{items or '<p class="panel">No try is finished yet.</p>'}</div></section>"""


def _try(page: ProblemComparison, review: Review[Judgement], title: str) -> str:
    solved = review.score.result is Result.SOLVED
    return f"""<details><summary><strong>{review.planned.number}.
{raw(title)}, {text(page.label(review))}, run {review.planned.run}</strong>
{figures(review, "Solved" if solved else "Not solved")}</summary>
<div class="panel"><p>{_what_happened(review.score)}</p>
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
    return how_to_read(page, _rules())


def _rules() -> Iterator[str]:
    yield (
        "This is one set of problems and one model. It does not show which skill is better in "
        "general."
    )
    yield (
        "A program solves a problem only if it passes every test, and most of the tests are "
        "hidden. The agent is told to stay "
        f"under {TOLD_SECONDS} seconds for each test, and the judge allows a little more."
    )
    yield (
        "A gap counts only if chance alone would give one as big less than 1 time in 60, for "
        "setups that are equally good at every problem. Three pairs are compared, so the chance "
        "of any wrong call is under 5%."
    )
    yield (
        "The problems are public, so the model may have seen them, or their answers, in training. "
        "That helps every setup the same way."
    )
    yield (
        "Many of the published tests are smaller than the contest’s own, so a program that is too "
        "slow for the contest can pass here."
    )
