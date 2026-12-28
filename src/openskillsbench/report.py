"""The results page of a comparison, and the page about the bugs that reviews found."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from openskillsbench.model import AnyTask, Finding, ProblemSet, Score, Task, Unmatched, UserError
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
from openskillsbench.problems import summary
from openskillsbench.problems.judge import judge_saved
from openskillsbench.problems.page import to_html
from openskillsbench.results import Comparison, Gap, Review, duration, money, read_review, warnings
from openskillsbench.runs import Run, SavedReview, saved_reviews, write_file
from openskillsbench.runs import spent as spent_usd
from openskillsbench.scoring import score_review
from openskillsbench.summary import (
    BUGS_TO_COMPARE,
    CLEAR_GAP,
    WORDS,
    BugComparison,
    BugResult,
    bug_answer,
    by_setup,
    gaps,
    to_json,
)

CALLS = {
    "more": ("good", "More bugs"),
    "fewer": ("bad", "Fewer bugs"),
    "too close to call": ("open", "Too close to call"),
}


def write_results(run: Run, task: AnyTask, key: str | None = None) -> Path:
    if run.task_fingerprint != task.fingerprint:
        raise UserError(
            f"The task has changed since the run in {run.folder}, so scoring it again would give "
            "wrong numbers. The results page it already has was left as it is."
        )
    if isinstance(task, ProblemSet):
        data, html = _problem_results(run, task, key)
    else:
        data, html = _bug_results(run, task)
    write_file(run.folder / "results.json", (json.dumps(data, indent=2) + "\n").encode(), key)
    target = run.folder / "results.html"
    write_file(target, html.encode("utf-8", "replace"), key)
    return target


def _bug_results(run: Run, task: Task) -> tuple[dict[str, Any], str]:
    reviews = [read_review(run, saved, _score(task, saved)) for saved in saved_reviews(run)]
    page = Comparison(run, task, by_setup(run.setups, reviews), spent_usd(run))
    parts = (_answer, _numbers, _bugs, _by_hand, _reviews, _how_to_read)
    return to_json(page), document(page, _intro(page), (part(page) for part in parts))


def _problem_results(run: Run, task: ProblemSet, key: str | None) -> tuple[dict[str, Any], str]:
    reviews = [
        read_review(run, saved, judge_saved(task, saved, run.id, key))
        for saved in saved_reviews(run)
    ]
    page = Comparison(run, task, summary.by_setup(run.setups, reviews), spent_usd(run))
    return summary.to_json(page), to_html(page)


def _score(task: Task, saved: SavedReview) -> Score:
    findings = saved.folder / "findings.txt"
    return score_review(findings.read_text("utf-8") if findings.exists() else None, task)


def _place(finding: Finding) -> str:
    return f"<code>{raw(finding.file)}<wbr>:{finding.line}</code>"


def _intro(page: BugComparison) -> str:
    return (
        f"Code review task: {text(page.task.title)}. Model: {text(page.run.settings.model.name)}. "
        f"{len(page.reviews)} of {len(page.run.plan)} reviews done on this run, "
        f"started {text(page.run.created[:10])}. "
        f"{spent(page)}, including reviews that did not finish."
    )


def _answer(page: BugComparison) -> str:
    if len(page.task.bugs) != BUGS_TO_COMPARE:
        return notice(
            "Measuring the bugs",
            f"This task still holds {len(page.task.bugs)} bugs, to measure how hard each one is\n"
            f"without a skill. Only {BUGS_TO_COMPARE} of them will be kept to compare skills.",
        )
    sentences = bug_answer(page.results, page.runs)
    if not sentences:
        return notice(
            "Not finished yet",
            f"{len(page.reviews)} of {len(page.run.plan)} reviews are done, so there is no\n"
            "conclusion yet. Run the same command again to do the rest.",
        )
    rows = "".join(_call(gap) for gap in gaps(page.results, page.runs))
    return answer(sentences, warnings(page.results, WORDS), rows, "Bugs found")


def _call(gap: Gap[BugResult]) -> str:
    colour, words = CALLS[gap.verdict]
    mine, theirs = gap.first.bugs_per_review or 0, gap.second.bugs_per_review or 0
    return f"""<li class="row"><p><strong>{text(gap.first.setup.label)}</strong>
against {text(gap.second.name)}</p>
<p class="muted">{mine:.1f} bugs against {theirs:.1f}</p>
<p class="big">{gap.difference:+.1f}</p>
<p class="call {colour}"><strong>{words}</strong></p></li>"""


def _numbers(page: BugComparison) -> str:
    most = len(page.task.bugs)
    spread = "".join(_spread(result, most) for result in page.results)
    head = ("Average of the runs", *(text(result.setup.label) for result in page.results))
    rows = [
        (label, *(show(result) if result.reviews else "–" for result in page.results))
        for label, show in _figures(most)
    ]
    return f"""<section aria-labelledby="numbers"><h2 id="numbers">The numbers</h2>
<p class="say">Each block is one review, placed by how many of the {most} bugs it found.
The figure beside them is the average.</p>
<div class="rows">{spread}</div>
<div class="panel">{table("Effectiveness and cost for each setup", head, rows, "three")}</div>
</section>"""


def _figures(most: int) -> tuple[tuple[str, Any], ...]:
    def per_bug(result: BugResult) -> str:
        return "no bug found" if result.cost_per_bug is None else money(result.cost_per_bug)

    def loaded(result: BugResult) -> str:
        return f"{result.loaded} of {len(result.reviews)}" if result.setup.skill else "–"

    return (
        (
            f"<b>Effectiveness:</b> bugs found, out of {most}",
            lambda r: f'<span class="big">{r.bugs_per_review:.1f}</span>',
        ),
        ("Lowest and highest run", lambda r: f"{min(r.bugs)} to {max(r.bugs)}"),
        ("False alarms per review", lambda r: f"{r.false_alarms:.1f}"),
        ("Runs where the skill loaded", loaded),
        ("<b>Cost</b> per review", lambda r: f'<span class="big">{money(r.cost_usd)}</span>'),
        ("Cost per bug found", per_bug),
        ("Time per review", lambda r: duration(r.seconds)),
        ("Tokens per review", lambda r: f"{r.tokens:,.0f}"),
    )


def _spread(result: BugResult, most: int) -> str:
    counts = Counter(result.bugs)
    columns = "".join(
        f"<span>{'<i></i>' * counts[number]}<b>{number}</b></span>" for number in range(most + 1)
    )
    runs = ", ".join(str(number) for number in result.bugs) or "no reviews yet"
    average = "–" if result.bugs_per_review is None else f"{result.bugs_per_review:.1f}"
    return f"""<div class="row spread"><p><strong>{text(result.setup.label)}</strong></p>
<div class="scale" role="img" aria-label="Bugs found in each run: {runs}">{columns}</div>
<p class="big">{average}</p></div>"""


def _bugs(page: BugComparison) -> str:
    head = ("Planted bug", *(text(result.setup.label) for result in page.results))
    rows = [
        (
            f"{text(bug.title)}<br><code>{text(bug.places[0].file)}:{bug.places[0].first}</code>",
            *(f"{result.found(bug.id)} of {len(result.reviews)}" for result in page.results),
        )
        for bug in page.task.bugs
    ]
    return f"""<section aria-labelledby="bugs"><h2 id="bugs">Which bugs each setup found</h2>
<div class="panel">{table("Runs that found each planted bug", head, rows, "three")}</div>
</section>"""


def _by_hand(page: BugComparison) -> str:
    rows = [
        (
            f"{text(result.setup.label)}, run {review.planned.run}",
            _place(miss.finding),
            raw(miss.finding.problem),
            _miss_note(page.task, miss),
        )
        for result in page.results
        for review in result.reviews
        for miss in review.score.unmatched
    ]
    head = ("Review", "Place", "What the review said", "Note")
    found = table("Findings that match no planted bug", head, rows, "list")
    return f"""<section aria-labelledby="hand"><h2 id="hand">Findings to check by hand</h2>
<p class="say">These are on no planted bug. They count as false alarms unless a person reads
them and decides otherwise.</p>
<div class="panel">{found if rows else "<p>There are none.</p>"}</div></section>"""


def _miss_note(task: Task, miss: Unmatched) -> str:
    title = next((item.title for item in task.look_alikes if item.id == miss.look_alike), None)
    return f"False alarm on a look-alike: {text(title)}" if title else "False alarm"


def _reviews(page: BugComparison) -> str:
    items = "".join(_review(page, review) for review in page.reviews)
    return f"""<section aria-labelledby="every"><h2 id="every">Every review</h2>
<p class="say">In the order they ran. Open one to see its findings.</p>
<div class="rows">{items or '<p class="panel">No review is finished yet.</p>'}</div></section>"""


def _review(page: BugComparison, review: Review[Score]) -> str:
    titles = {bug.id: bug.title for bug in page.task.bugs}
    results = [
        *((hit.finding, f"Found: {text(titles[hit.bug])}") for hit in review.score.matches),
        *((miss.finding, _miss_note(page.task, miss)) for miss in review.score.unmatched),
    ]
    rows = [(_place(finding), raw(finding.problem), result) for finding, result in results]
    body = "<p>It reported no findings.</p>"
    if not review.score.readable:
        body = "<p>Its findings file could not be read, so it counts as no findings.</p>"
    elif rows:
        body = table("Its findings", ("Place", "What the review said", "Result"), rows, "list")
    shown = figures(
        review,
        f"{count(len(review.score.bugs_found), 'bug')} found",
        count(len(review.score.unmatched), "false alarm"),
    )
    return f"""<details><summary><strong>{review.planned.number}.
{text(page.label(review))}, run {review.planned.run}</strong>{shown}</summary>
<div class="panel">{body}</div></details>"""


def _how_to_read(page: BugComparison) -> str:
    rule = f"A gap counts only from {CLEAR_GAP} bugs per review. Smaller gaps are often luck."
    if page.runs == 5:
        rule += " In a simulation two equal skills were wrongly called different "
        rule += "about 3% of the time."
    scope = "This is one task and one model. It does not show which skill is better in general."
    return how_to_read(page, (scope, rule))
