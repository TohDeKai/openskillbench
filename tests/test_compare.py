import socket
import threading
from dataclasses import replace
from pathlib import Path

import pytest
from design_files import finish, small_set
from test_runs import KEY, Reviewer, make_order, make_work, start

from openskillsbench import compare, runs, sandbox
from openskillsbench.model import Prices, Stopped, UserError
from openskillsbench.tasks import load_task


def test_a_free_trial_is_saved_as_the_stand_in_and_not_as_the_model_it_stands_for(
    tmp_path: Path,
) -> None:
    real = make_order(tmp_path)
    model = replace(real.settings.model, thinking="low")
    settings = replace(real.settings, model=model, task="refunds")

    order = compare.make_order(settings, real.setups, real.task, made_up=True)

    with compare.connect(order, load_task("refunds"), None) as (asked, _):
        assert order.settings.model == replace(asked, address="stand-in")
    assert order.settings.model.name == "stand-in"
    assert order.settings.model.thinking == "low"
    assert order.stand_in


def test_a_model_without_a_key_is_asked_with_a_placeholder_that_no_file_can_hold_by_chance(
    tmp_path: Path,
) -> None:
    order = make_order(tmp_path)
    model = replace(
        order.settings.model,
        address="http://localhost:8080",
        key_variable="",
        prices=Prices(0, 0, 0, 0),
    )
    keyless = replace(order, settings=replace(order.settings, model=model))

    with compare.connect(keyless, order.task, None) as (asked, key):
        assert asked == model
        assert key == compare.NO_KEY
    with pytest.raises(UserError, match="no API key"), compare.connect(order, order.task, None):
        pass


def test_a_local_model_that_does_not_run_is_told_before_anything_starts(tmp_path: Path) -> None:
    model = make_order(tmp_path).settings.model
    with socket.create_server(("127.0.0.1", 0)) as server:
        port = server.getsockname()[1]
        local = replace(model, address=f"http://localhost:{port}")
        compare.check_answers(local)
        compare.check_answers(replace(local, address=f"http://host.docker.internal:{port}"))

    with pytest.raises(UserError, match=f"Nothing answers at http://localhost:{port}"):
        compare.check_answers(local)
    # Whether a provider answers is only known once it is asked.
    compare.check_answers(replace(model, address="https://nowhere.invalid"))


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
