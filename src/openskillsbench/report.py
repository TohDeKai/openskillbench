"""The results page of a comparison, and the page about the bugs that reviews found."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import replace
from pathlib import Path
from typing import Any

from openskillsbench import number_table
from openskillsbench.designs import live
from openskillsbench.designs import page as designs_page
from openskillsbench.designs import summary as designs_summary
from openskillsbench.designs.choices import load_choices, make_rounds
from openskillsbench.designs.looks import look_at
from openskillsbench.fixes.page import BUGS
from openskillsbench.model import (
    AnyTask,
    BriefSet,
    CaseSet,
    Finding,
    Score,
    Task,
    TestedTask,
    Unmatched,
    UserError,
)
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
from openskillsbench.problems import summary
from openskillsbench.problems.page import PROBLEMS, to_html
from openskillsbench.results import Comparison, Gap, Review, read_review, warnings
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
from openskillsbench.verdicts import judge_saved

CALLS = {
    "more": "More bugs",
    "fewer": "Fewer bugs",
    "too close to call": "Too close to call",
}


def write_results(run: Run, task: AnyTask, key: str | None = None) -> Path:
    if run.task_fingerprint != task.fingerprint:
        raise UserError(
            f"The task has changed since the run in {run.folder}, so scoring it again would give "
            "wrong numbers. The results page it already has was left as it is."
        )
    if isinstance(task, TestedTask):
        data, html = _tested_results(run, task, key)
    elif isinstance(task, BriefSet):
        data, html = _design_results(run, task, key)
    else:
        data, html = _bug_results(run, task)
    write_file(run.folder / "results.json", (json.dumps(data, indent=2) + "\n").encode(), key)
    target = run.folder / "results.html"
    write_file(target, html.encode("utf-8", "replace"), key)
    return target


def _bug_results(run: Run, task: Task) -> tuple[dict[str, Any], str]:
    reviews = [read_review(run, saved, _score(task, saved)) for saved in saved_reviews(run)]
    page = Comparison(run, task, by_setup(run.setups, reviews), spent_usd(run))
    said = facts(page, f"Code review: {task.title}", "reviews", len(run.plan))
    parts = (_bugs, _numbers, _by_hand, _reviews, _how_to_read)
    return to_json(page), document(page, _answer(page), said, [part(page) for part in parts])


def _tested_results(run: Run, task: TestedTask, key: str | None) -> tuple[dict[str, Any], str]:
    reviews = [
        read_review(run, saved, judge_saved(task, saved, run.id, key))
        for saved in saved_reviews(run)
    ]
    page = Comparison(run, task, summary.by_setup(run.setups, reviews), spent_usd(run))
    return summary.to_json(page), to_html(page, BUGS if isinstance(task, CaseSet) else PROBLEMS)


def _design_results(run: Run, task: BriefSet, key: str | None) -> tuple[dict[str, Any], str]:
    reviews = [
        read_review(run, saved, look_at(saved.folder, run.id, key)) for saved in saved_reviews(run)
    ]
    results = designs_summary.by_setup(run.setups, reviews)
    page = designs_summary.DesignComparison(run, task, results, spent_usd(run))
    choices = load_choices(run)
    if choices.is_revealed:
        rounds = make_rounds(run, task)
        fonts = live.save(run, rounds, {setup.id: setup.label for setup in run.setups}, key)
        page = replace(page, rounds=rounds, places=choices.rounds, has_fonts=fonts)
    return designs_summary.to_json(page), designs_page.to_html(page)


def _score(task: Task, saved: SavedReview) -> Score:
    findings = saved.folder / "findings.txt"
    return score_review(findings.read_text("utf-8") if findings.exists() else None, task)


def _place(finding: Finding) -> str:
    return f"<code>{raw(finding.file)}<wbr>:{finding.line}</code>"


def _answer(page: BugComparison) -> Top:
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
            "conclusion yet. Go on with the comparison to do the rest.",
        )
    most = len(page.task.bugs)
    lanes = [
        Lane(
            result,
            f"{result.bugs_per_review:.1f} of {most}",
            "bugs found",
            f"per review, with {result.false_alarms:.1f} false alarms",
            # In the middle of the column of its number, as each review is.
            ((result.bugs_per_review or 0) + 0.5) / (most + 1),
            _spread(result, most),
        )
        for result in in_lanes(page)
    ]
    notes = warnings(page.results, WORDS)
    return answer(sentences[0], notes, lanes, gaps(page.results, page.runs), _call)


def _call(gap: Gap[BugResult]) -> tuple[str, str]:
    mine, theirs = gap.first.bugs_per_review or 0, gap.second.bugs_per_review or 0
    return CALLS[gap.verdict], f"{mine:.1f} bugs against {theirs:.1f}"


def _spread(result: BugResult, most: int) -> str:
    """One block for each review, above the number of bugs that it found."""
    counts = Counter(result.bugs)
    columns = "".join(
        f"<span>{'<i></i>' * counts[number]}<b>{number}</b></span>" for number in range(most + 1)
    )
    runs = ", ".join(map(str, result.bugs))
    label = f"Bugs found in each review: {runs}"
    return f'<div class="scale" role="img" aria-label="{label}">{columns}</div>'


def _numbers(page: BugComparison) -> str:
    rows: tuple[Row[BugResult], ...] = (
        Row(
            "Bugs found, lowest and highest",
            lambda r: f"{min(r.bugs)} to {max(r.bugs)}",
            lambda r: r.bugs_per_review,
            lower="fewer on average",
            higher="more on average",
            is_more_better=True,
        ),
        Row("False alarms per review", lambda r: f"{r.false_alarms:.1f}", lambda r: r.false_alarms),
        number_table.cost("Cost per review", lambda r: r.cost_usd),
        number_table.cost("Cost per bug found", lambda r: r.cost_per_bug, "no bug found"),
        number_table.time("Time per review"),
        number_table.tokens("Tokens per review"),
        number_table.loaded("Reviews where the skill loaded"),
        number_table.share("Reviews where it had to be told to go on", lambda r: r.told_to_go_on),
        number_table.share("Reviews that a limit stopped", lambda r: r.stopped),
    )
    return section("numbers", "The numbers", numbers(in_lanes(page), "All reviews", rows))


def _bugs(page: BugComparison) -> str:
    head = ("Planted bug", *(text(result.setup.label) for result in in_lanes(page)))
    rows = [
        (
            f"{text(bug.title)}<br><code>{text(bug.places[0].file)}:{bug.places[0].first}</code>",
            *(_times(result, bug.id) for result in in_lanes(page)),
        )
        for bug in page.task.bugs
    ]
    body = table("Reviews that found each planted bug", head, rows, "three")
    return section("bugs", "Which bugs were found", body)


def _times(result: BugResult, bug: str) -> str:
    return f"{result.found(bug)} of {len(result.reviews)}" if result.reviews else "–"


def _by_hand(page: BugComparison) -> str:
    rows = [
        (
            f"{text(result.setup.label)}, run {review.planned.run}",
            _place(miss.finding),
            raw(miss.finding.problem),
            _miss_note(page.task, miss),
        )
        for result in in_lanes(page)
        for review in result.reviews
        for miss in review.score.unmatched
    ]
    head = ("Review", "Place", "What the review said", "Note")
    found = table("Findings that match no planted bug", head, rows, "list")
    say = """<p class="quiet">These count as false alarms unless a person reads them and decides
otherwise.</p>"""
    hint = f"{count(len(rows), 'finding')} on no planted bug"
    return fold("hand", "Findings to check by hand", hint, say + found if rows else "<p>None.</p>")


def _miss_note(task: Task, miss: Unmatched) -> str:
    title = next((item.title for item in task.look_alikes if item.id == miss.look_alike), None)
    return f"False alarm on a look-alike: {text(title)}" if title else "False alarm"


def _reviews(page: BugComparison) -> str:
    items = "".join(_review(page, review) for review in page.reviews)
    hint = f"{count(len(page.reviews), 'review')}, with what each one said"
    body = f"""<div class="rows">{items or "<p>No review is finished yet.</p>"}</div>"""
    return fold("every", "Every review", hint, body)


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
<div class="inside">{body}</div></details>"""


def _how_to_read(page: BugComparison) -> str:
    rule = f"A gap counts only from {CLEAR_GAP} bugs per review. Smaller gaps are often luck."
    if page.runs == 5:
        rule += " In a simulation two equal skills were wrongly called different "
        rule += "about 3% of the time."
    scope = "This is one task and one model. It does not show which skill is better in general."
    return how_to_read(page, (scope, rule), ())
