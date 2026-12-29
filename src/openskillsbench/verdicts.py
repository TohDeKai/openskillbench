"""Judges one try at a problem or a bug with the hidden tests that belong to it."""

from __future__ import annotations

from openskillsbench.fixes import judge as fixes
from openskillsbench.model import CaseSet, Judgement, TestedTask
from openskillsbench.problems import judge as problems
from openskillsbench.runs import SavedReview


def judge_saved(
    task: TestedTask, saved: SavedReview, run_id: str, key: str | None = None
) -> Judgement:
    if isinstance(task, CaseSet):
        return fixes.judge_saved(task, saved, run_id, key)
    return problems.judge_saved(task, saved, run_id, key)
