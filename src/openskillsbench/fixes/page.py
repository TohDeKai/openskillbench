"""What the results page says about the bugs that were fixed, with the change of every try."""

from __future__ import annotations

from itertools import islice

from openskillsbench.fixes import changes, project_of
from openskillsbench.fixes.judge import read_changes
from openskillsbench.model import Case, Judgement, Result
from openskillsbench.page import count, fold, raw, table, text
from openskillsbench.problems.page import About, title_and_id
from openskillsbench.problems.summary import ProblemComparison
from openskillsbench.results import Review
from openskillsbench.runs import CHANGES_FILE

MAX_LINES = 400
TAGS = {"": "b", "+": "ins", "-": "del", "@": "i", " ": "span"}


def _row(case: Case) -> str:
    return f'{title_and_id(case)} <span class="quiet">{text(case.group)}</span>'


def _causes(page: ProblemComparison) -> str:
    rows = [
        (raw(case.title), text(case.cause), text(case.group))
        for case in page.task.problems
        if isinstance(case, Case)
    ]
    body = table("The cause of each bug", ("Bug", "What was wrong", "Kind"), rows, "list")
    return fold("causes", "What was wrong", "The cause of each bug", body)


def _what_happened(page: ProblemComparison, review: Review[Judgement]) -> str:
    if review.score.result is Result.UNCHANGED:
        return "<p>It changed nothing in the project.</p>"
    case = next(it for it in page.task.problems if it.id == review.planned.problem)
    shown = ""
    if isinstance(case, Case) and review.folder:
        shown = _diff(case, read_changes(review.folder))
    return f"""{_checks(review.score)}<p>What it changed:</p>{shown}
<p>All of it is in <code>{CHANGES_FILE}</code> under <code>reviews/{text(review.planned.id)}</code>
in the run folder.</p>"""


def _checks(score: Judgement) -> str:
    if score.is_solved:
        return f"<p>It passed all {score.tests} checks.</p>"
    failed = "".join(f"<li>{text(line)}</li>" for line in score.detail.splitlines())
    return f"""<p>It failed {score.tests - score.passed} of {score.tests} checks. These are not true
after its change:</p><ul class="rules">{failed}</ul>"""


def _diff(case: Case, changed: changes.Changes) -> str:
    lines = list(islice(changes.diff(project_of(case), changed), MAX_LINES + 1))
    shown = "".join(
        f"<{TAGS[mark]}>{text(line)}</{TAGS[mark]}>" for mark, line in lines[:MAX_LINES]
    )
    more = ""
    if len(lines) > MAX_LINES:
        more = f"<p>Only the first {count(MAX_LINES, 'line')} are shown here.</p>"
    return f'<pre class="diff" tabindex="0" aria-label="Changed lines">{shown}</pre>{more}'


BUGS = About(
    choose="tick only these under “Bugs” in the app, and set Repeats to 5.",
    runs=5,
    # With 4 bugs and 5 runs each, fixing 70% instead of 30% is seen less than half the time.
    few=4,
    row=_row,
    after_table=_causes,
    each_try="what each one changed",
    what_happened=_what_happened,
    key=(
        "These projects are small. In a large one, finding the right place is a bigger part of "
        "the work.",
    ),
    rules=(
        "A bug counts as fixed only if every hidden check passes. The checks try out what was "
        "reported, everything else that the project’s README says, and the project’s own tests as "
        "they were before.",
        "For every bug there are known fixes that look right and are not. The checks were tried "
        "on those too, and refuse each one.",
    ),
)
