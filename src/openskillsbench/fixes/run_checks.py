"""Runs the hidden checks on a changed project, inside a sealed container.

Each check gets a process and a fresh copy of the project, so that none can disturb the next.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import unittest
from contextlib import suppress
from pathlib import Path
from tempfile import TemporaryDirectory

# The project's own tests, as one check.
OWN_TESTS = "tests"
MAX_DETAIL = 300


def main(home: Path) -> None:
    settings = json.loads((home / "settings.json").read_text())
    for name in settings["checks"]:
        print(json.dumps(run(home, name, settings["seconds"])), flush=True)


def run(home: Path, name: str, seconds: float) -> dict[str, object]:
    with TemporaryDirectory() as folder:
        project, said = Path(folder, "project"), Path(folder, "said.json")
        shutil.copytree(home / "project", project)
        command = (sys.executable, __file__, name, str(home / "checks.py"), str(said))
        started = time.monotonic()
        process = subprocess.Popen(
            command,
            cwd=project,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        is_over = True
        try:
            process.wait(seconds)
        except subprocess.TimeoutExpired:
            is_over = False
        took = time.monotonic() - started
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        process.wait()
        report = {"ended": "failed" if is_over else "hung", "detail": ""}
        if said.exists():
            report = json.loads(said.read_text())
        return {"name": name, "seconds": took, **report}


def check(name: str, checks: str, said: Path) -> None:
    """Do one check, and save how it ended. Only that file counts, not the exit code."""
    sys.path.insert(0, os.getcwd())
    result = unittest.TestResult()
    try:
        find(name, checks).run(result)
        problems = [*result.failures, *result.errors]
        passed = result.testsRun > 0 and result.wasSuccessful()
        detail = what_failed(problems[0][1]) if problems else ""
    except BaseException as error:
        passed, detail = False, f"{type(error).__name__}: {error}"
    ended = "passed" if passed else "failed"
    temporary = said.with_suffix(".tmp")
    temporary.write_text(json.dumps({"ended": ended, "detail": detail[:MAX_DETAIL]}))
    temporary.rename(said)
    sys.stdout.flush()
    # Threads that wait for each other for ever would keep a normal exit from happening.
    os._exit(0)


def what_failed(traceback: str) -> str:
    """The line that names the error. A long comparison can follow it."""
    after = traceback.rpartition("Traceback (most recent call last):")[2]
    return next((line for line in after.splitlines() if line.strip() and line[0] != " "), "")


def find(name: str, checks: str) -> unittest.TestSuite | unittest.TestCase:
    if name == OWN_TESTS:
        return unittest.defaultTestLoader.discover("tests", top_level_dir=".")
    spec = importlib.util.spec_from_file_location("checks", checks)
    if spec is None or spec.loader is None:
        raise ImportError(f"{checks} cannot be loaded")
    module = importlib.util.module_from_spec(spec)
    sys.modules["checks"] = module
    spec.loader.exec_module(module)
    return unittest.defaultTestLoader.loadTestsFromName(name, module)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        check(sys.argv[1], sys.argv[2], Path(sys.argv[3]))
    else:
        main(Path(__file__).parent)
