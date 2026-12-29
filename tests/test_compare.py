import threading
from dataclasses import replace
from pathlib import Path

import pytest
from design_files import finish, small_set
from test_runs import KEY, Reviewer, make_order, make_work, start

from openskillsbench import compare, runs, sandbox
from openskillsbench.model import Stopped
from openskillsbench.tasks import load_task


def test_a_free_trial_is_saved_as_the_stand_in_and_not_as_the_model_it_stands_for(
    tmp_path: Path,
) -> None:
    real = make_order(tmp_path)
    settings = replace(real.settings, model=replace(real.settings.model, thinking="low"))

    order = compare.make_order(settings, real.setups, real.task, made_up=True)

    with compare.connect(order, load_task("refunds"), None) as (asked, _):
        assert order.settings.model == replace(asked, address="stand-in")
    assert order.settings.model.name == "stand-in"
    assert order.settings.model.thinking == "low"
    assert order.stand_in


def test_a_preview_counts_what_is_left_and_guesses_only_the_cost_of_that(tmp_path: Path) -> None:
    order = make_order(tmp_path)
    before = compare.preview(order, None)
    run = start(tmp_path, order)
    next(runs.carry_out(run, make_work(run, Reviewer())))

    after = compare.preview(order, run)

    assert (before.done, before.left) == (0, 6)
    assert (after.done, after.left) == (1, 5)
    assert after.cost == pytest.approx(tuple(it * 5 / 6 for it in before.cost))


def test_progress_on_designs_says_nothing_about_their_makers_or_what_each_cost(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    task = small_set()
    run = finish(tmp_path, task)
    saved = runs.saved_reviews(run)
    monkeypatch.setattr(sandbox, "remove_leftovers", lambda run_id: None)
    monkeypatch.setattr(compare, "hand_out", lambda task, folder: None)
    monkeypatch.setattr(runs, "saved_reviews", lambda run: ())
    monkeypatch.setattr(runs, "carry_out", lambda run, work, only: iter(saved))

    steps = list(compare.carry_out(run, task, run.settings.model, KEY))

    assert [step.done for step in steps] == [1, 2, 3, 4, 5, 6]
    assert {step.what for step in steps} == {"brief-1: page made", "brief-2: page made"}
    assert all(step.cost_usd is None for step in steps)


def test_nothing_starts_after_a_comparison_was_told_to_stop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = start(tmp_path, make_order(tmp_path))
    monkeypatch.setattr(sandbox, "remove_leftovers", lambda run_id: None)
    monkeypatch.setattr(sandbox, "ensure_image", lambda browser: pytest.fail("it went on"))
    stop = threading.Event()
    stop.set()

    with pytest.raises(Stopped):
        list(compare.carry_out(run, load_task("refunds"), run.settings.model, KEY, stop=stop))

    assert not runs.saved_reviews(run)
