"""The command that opens the app, and the app with nothing replaced but the model."""

import os
import re
import signal
import subprocess
import sys
from pathlib import Path

import pytest
from app_browser import Browser, opened, wait_until
from test_app import FREE, home, root, start

__all__ = ["home", "root"]


@pytest.mark.parametrize("how", [signal.SIGINT, signal.SIGHUP, signal.SIGTERM])
def test_the_command_prints_the_address_and_closes_cleanly(
    tmp_path: Path, how: signal.Signals
) -> None:
    """With Ctrl-C, by closing the terminal window, or when the system stops it."""
    command = [str(Path(sys.executable).with_name("openskillsbench")), "app", "--no-open"]
    settings = {**os.environ, "HOME": str(tmp_path)}
    with subprocess.Popen(
        command, cwd=tmp_path, env=settings, stdout=subprocess.PIPE, text=True
    ) as process:
        assert process.stdout
        try:
            found = re.search(r"http://\S+", process.stdout.readline())
            assert found
            assert Browser(found[0]).get("runs").status == 200
            process.send_signal(how)
            left, _ = process.communicate(timeout=30)
        finally:
            process.kill()

    assert process.returncode == 0
    assert "What is finished is saved" in left


@pytest.mark.docker
def test_a_free_comparison_is_stopped_and_finished_in_real_containers(
    root: Path, home: Path
) -> None:
    with opened(root, home) as app:
        start(app, **{**FREE, "runs": "2"})
        wait_until(lambda: app.state()["done"].startswith("1 of 6"), "one done", seconds=300)
        app.post("stop")
        stopped = app.wait_for("stopped")
        [run] = root.iterdir()
        before = {path: path.read_bytes() for path in run.glob("reviews/*/review.json")}
        assert 1 <= len(before) < 6
        assert "Going on does not repeat it" in stopped.words

        app.post("go-on", total="5", per_review="0.5")
        done = app.wait_for("done", seconds=300)

    assert "6 of 6" in done.words
    assert all(path.read_bytes() == data for path, data in before.items())
    assert (run / "results.html").exists()
    for kind in (("ps", "--all"), ("network", "ls")):
        label = f"label=openskillsbench.run={run.name}"
        assert not subprocess.check_output(["docker", *kind, "--quiet", "--filter", label])
