"""The lanes of a comparison that has no results yet: what is planned, and how far each one is."""

from __future__ import annotations

from dataclasses import dataclass
from html import escape

from openskillsbench.compare import Preview
from openskillsbench.model import BriefSet, SetupId
from openskillsbench.runs import Run, choose, is_saved, make_plan

# With more tries than this, a cell for each would be too narrow to see.
MOST_CELLS = 48


@dataclass(frozen=True, slots=True)
class Lane:
    name: str
    size: int
    done: int = 0
    is_busy: bool = False
    is_skill: bool = True


def lanes_of(
    plan: Preview, run: Run | None, *, has_started: bool = False, is_running: bool = False
) -> tuple[Lane, ...]:
    """The skills first and then no skill, as on the results page."""
    tries = choose(run.plan if run else make_plan(plan.order), plan.only)
    left = [planned for planned in tries if not (run and is_saved(run, planned))]
    # Tries are done in the order of the plan, so the first one left is the one that runs.
    busy = left[0].setup if is_running and left else None
    if (run or has_started) and isinstance(plan.order.task, BriefSet):
        # Which setup has just made a page must not be seen before the pages are ranked.
        return (Lane("All pages", len(tries), len(tries) - len(left), busy is not None),)

    def lane(setup: SetupId, label: str, is_skill: bool) -> Lane:
        size = sum(planned.setup == setup for planned in tries)
        done = size - sum(planned.setup == setup for planned in left)
        return Lane(label, size, done, busy == setup, is_skill)

    ordered = sorted(plan.order.setups, key=lambda it: it.skill is None)
    lanes = (lane(it.id, it.label, it.skill is not None) for it in ordered)
    return tuple(it for it in lanes if it.size)


def lanes_html(lanes: tuple[Lane, ...]) -> str:
    has_begun = any(lane.done or lane.is_busy for lane in lanes)
    return f'<div class="lanes plan">{"".join(_lane(lane, has_begun) for lane in lanes)}</div>'


def _lane(lane: Lane, has_begun: bool) -> str:
    said = f"{lane.done} of {lane.size} done" if has_begun else f"{lane.size} to do"
    return f"""<div class="lane{"" if lane.is_skill else " none"}">
<p class="name">{escape(lane.name)}</p>{_cells(lane)}<p class="count">{said}</p></div>"""


def _cells(lane: Lane) -> str:
    """One cell for each try. The words beside them say the same, so they are not read aloud."""
    if lane.size > MOST_CELLS:
        return f'<progress max="{lane.size}" value="{lane.done}" aria-hidden="true"></progress>'
    kinds = ["done"] * lane.done + ["busy"] * lane.is_busy
    kinds += [""] * (lane.size - len(kinds))
    cells = "".join(f'<i class="{kind}"></i>' if kind else "<i></i>" for kind in kinds)
    return f'<div class="cells" aria-hidden="true">{cells}</div>'
