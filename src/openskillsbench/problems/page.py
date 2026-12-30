"""The results page about the problems that were solved. The one about bugs builds on it."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from openskillsbench import number_table
from openskillsbench.model import Case, Judgement, Problem, Result
from openskillsbench.number_table import Row, numbers
from openskillsbench.page import (
    Lane,
    Top,
    answer,
    count,
    document,
    facts,
    figures,
    fold,
    how_to_read,
    in_lanes,
    notice,
    raw,
    section,
    table,
    text,
)
from openskillsbench.problems import TOLD_SECONDS
from openskillsbench.problems.summary import (
    ProblemComparison,
    ProblemResult,
    gaps,
    problem_answer,
    wording_of,
)
from openskillsbench.results import Gap, Review, duration, warnings

# With 3 runs each, this many problems often show a modest difference.
PLENTY = 40


@dataclass(frozen=True, slots=True)
class About:
    """What this page says in another way for each kind of task. All of it is HTML."""

    # How to choose parts in the app, and how many repeats to set for them.
    choose: str
    runs: int
    # With this many parts or fewer, so many repeats seldom show even a large difference.
    few: int
    # The first cell of a row, for a part of the task.
    row: Callable[[Any], str]
    # What follows the table of parts.
    after_table: Callable[[ProblemComparison], str]
    # What is known about every try, and what this try did.
    each_try: str
    what_happened: Callable[[ProblemComparison, Review[Judgement]], str]
    key: tuple[str, ...]
    rules: tuple[str, ...]


def to_html(page: ProblemComparison, about: About) -> str:
    task = f"{page.task.title}, {count(len(page.task.problems), wording_of(page.task).part)}"
    parts = (
        _problems(page, about),
        about.after_table(page),
        _numbers(page),
        _tries(page, about),
        _how_to_read(page, about),
    )
    said = facts(page, task, "tries", _planned(page))
    return document(page, _answer(page, about), said, parts)


def _planned(page: ProblemComparison) -> int:
    return sum(_is_shown(page, planned.setup) for planned in page.run.plan)


def _is_shown(page: ProblemComparison, setup: str) -> bool:
    """While the problems are being measured, only the tries without a skill are asked for."""
    return page.task.is_chosen or setup == "none"


def _shown(page: ProblemComparison) -> tuple[ProblemResult, ...]:
    return tuple(result for result in in_lanes(page) if _is_shown(page, result.setup.id))


def _answer(page: ProblemComparison, about: About) -> Top:
    if not page.task.is_chosen:
        return _measured(page, about)
    size, wording = len(page.task.problems), wording_of(page.task)
    sentences = problem_answer(page.results, size, page.runs, wording)
    if not sentences:
        return notice(
            "Not finished yet",
            f"{len(page.reviews)} of {_planned(page)} tries are done, so there is no conclusion "
            "yet. Go on with the comparison to do the rest.",
        )
    lanes = [
        Lane(
            result,
            f"{result.solved} of {len(result.reviews)}",
            wording.solved,
            "per try",
            result.solved / len(result.reviews),
        )
        for result in in_lanes(page)
    ]
    notes = warnings(page.results, wording.words)

    def call(gap: Gap[ProblemResult]) -> tuple[str, str]:
        tries = count(len(gap.first.reviews), "try", "tries")
        why = f"{gap.first.solved} {wording.solved} against {gap.second.solved}, of {tries} each"
        if gap.verdict == "too close to call":
            return "Too close to call", why
        return f"{wording.solved.capitalize()} {gap.verdict}", why

    return answer(sentences[0], notes, lanes, gaps(page.results, size, page.runs), call)


def _measured(page: ProblemComparison, about: About) -> Top:
    """Say which parts leave room for a skill to help."""
    none, wording = page.results[0], wording_of(page.task)
    tried = [problem.id for problem in page.task.problems if none.tries(problem.id)]
    left = [name for name in tried if none.times_solved(name) < none.tries(name)]
    said = (
        f"Without a skill, the model {wording.solved} {len(tried) - len(left)} of "
        f"{count(len(tried), wording.part)} every time it tried."
    )
    if left:
        # The app offers only what a real model got wrong.
        button = "" if page.run.stand_in else "A button there does both for you. "
        names = ", ".join(f'"{name}"' for name in left)
        said += (
            f" The other {len(left)} {'leaves' if len(left) == 1 else 'leave'} room for a skill to "
            f"help. {_advice(len(left), about.few)}To compare skills on them, {about.choose} "
            f"{button}With a settings file, set runs = {about.runs} and put this line above "
            "[model]:</p>"
            f'<p class="copy"><code>problems = [{text(names)}]</code>'
        )
    return notice(f"Measuring the {wording.part}s", said)


def _advice(left: int, few: int) -> str:
    if left <= few:
        return "That is few, so only a very large difference between skills would show. "
    if left > PLENTY:
        return f"{PLENTY} are plenty, so you can delete some to save money. "
    return ""


def _numbers(page: ProblemComparison) -> str:
    wording = wording_of(page.task)

    per_solved, none_solved = f"Cost per {wording.part} {wording.solved}", f"none {wording.solved}"
    rows: tuple[Row[ProblemResult], ...] = (
        number_table.cost("Cost per try", lambda r: r.cost_usd),
        number_table.cost(per_solved, lambda r: r.cost_per_solved, none_solved),
        number_table.time("Time per try"),
        number_table.tokens("Tokens per try"),
        number_table.loaded("Tries where the skill loaded"),
        number_table.share("Tries where it had to be told to go on", lambda r: r.told_to_go_on),
        number_table.share("Tries that a limit stopped", lambda r: r.stopped),
    )
    return section("numbers", "The numbers", numbers(_shown(page), "All tries", rows))


def _problems(page: ProblemComparison, about: About) -> str:
    shown, wording = _shown(page), wording_of(page.task)
    head = (wording.part.capitalize(), *(text(result.setup.label) for result in shown))
    rows = [
        (about.row(part), *(_times(result, part.id) for result in shown))
        for part in page.task.problems
    ]
    body = table(f"Tries that {wording.solved} each {wording.part}", head, rows, "three")
    return section("problems", f"Which {wording.part}s were {wording.solved}", body)


def title_and_id(part: Problem | Case) -> str:
    return f"{raw(part.title)}<br><code>{text(part.id)}</code>"


def _times(result: ProblemResult, part: str) -> str:
    tries = result.tries(part)
    return f"{result.times_solved(part)} of {tries}" if tries else "–"


def _tries(page: ProblemComparison, about: About) -> str:
    titles = {part.id: part.title for part in page.task.problems}
    items = "".join(
        _try(page, about, review, titles[review.planned.problem]) for review in page.reviews
    )
    hint = f"{count(len(page.reviews), 'try', 'tries')}, with {about.each_try}"
    body = f"""<div class="rows">{items or "<p>No try is finished yet.</p>"}</div>"""
    return fold("every", "Every try", hint, body)


def _try(page: ProblemComparison, about: About, review: Review[Judgement], title: str) -> str:
    solved = wording_of(page.task).solved
    result = solved.capitalize() if review.score.is_solved else f"Not {solved}"
    return f"""<details><summary><strong>{review.planned.number}.
{raw(title)}, {text(page.label(review))}, run {review.planned.run}</strong>
{figures(review, result)}</summary>
<div class="inside">{about.what_happened(page, review)}</div></details>"""


def _how_to_read(page: ProblemComparison, about: About) -> str:
    key = (
        f"This is one set of {wording_of(page.task).part}s and one model. It does not show which "
        "skill is better in general.",
        "A gap counts only if chance alone would give one as big less than 1 time in 60, for "
        f"setups that are equally good at every {wording_of(page.task).part}. Three pairs are "
        "compared, so the chance of any wrong call is under 5%.",
        *about.key,
    )
    return how_to_read(page, key, about.rules)


def _program(page: ProblemComparison, review: Review[Judgement]) -> str:
    return f"""<p>{_what_it_did(review.score)}</p>
<p>Its program is <code>solution.txt</code> under
<code>reviews/{text(review.planned.id)}</code> in the run folder.</p>"""


def _what_it_did(score: Judgement) -> str:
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


PROBLEMS = About(
    choose="tick only these under “Problems” in the app, and set Repeats to 3.",
    runs=3,
    few=9,
    row=title_and_id,
    after_table=lambda page: "",
    each_try="what each program did",
    what_happened=_program,
    key=(
        "The problems are public, so the model may have seen them, or their answers, in "
        "training. That helps every setup the same way.",
    ),
    rules=(
        "A program solves a problem only if it passes every test, and most of the tests are "
        f"hidden. The agent is told to stay under {TOLD_SECONDS} seconds for each test, and the "
        "judge allows a little more.",
        "Many of the published tests are smaller than the contest’s own, so a program that is too "
        "slow for the contest can pass here.",
    ),
)
