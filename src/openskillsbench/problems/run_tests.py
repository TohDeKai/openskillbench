"""Runs a program on each input, inside a sealed container. The right answers are not in there."""

from __future__ import annotations

import json
import os
import resource
import signal
import subprocess
import sys
import time
from contextlib import suppress
from pathlib import Path

HERE = Path("/judge")
MAX_OUTPUT = 16 * 1024 * 1024
MAX_ERROR = 4096


def main() -> None:
    settings = json.loads((HERE / "settings.json").read_text())
    function = settings["function"]
    script = ("call.py", function) if function else ("solution.py",)
    for number in range(1, settings["tests"] + 1):
        report = run(script, HERE / "inputs" / str(number), settings["seconds"])
        print(json.dumps(report), flush=True)
        if report["ended"] != "ok":
            return


def run(script: tuple[str, ...], given: Path, seconds: float) -> dict[str, object]:
    output, errors = Path("/tmp/output"), Path("/tmp/errors")  # noqa: S108
    with given.open("rb") as stdin, output.open("wb") as out, errors.open("wb") as err:
        started = time.monotonic()
        process = subprocess.Popen(
            (sys.executable, *script),
            cwd=HERE,
            stdin=stdin,
            stdout=out,
            stderr=err,
            start_new_session=True,
            preexec_fn=limit_output,
        )
        ended = "ok"
        try:
            if process.wait(seconds):
                ended = "crashed"
        except subprocess.TimeoutExpired:
            ended = "too slow"
        took = time.monotonic() - started
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        process.wait()
    answer = output.read_text("utf-8", "replace") if ended == "ok" else ""
    said = errors.read_bytes()[-MAX_ERROR:].decode("utf-8", "replace").strip().splitlines()
    detail = said[-1] if said and ended == "crashed" else ""
    return {"ended": ended, "seconds": took, "output": answer, "detail": detail}


def limit_output() -> None:
    resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_OUTPUT, MAX_OUTPUT))


if __name__ == "__main__":
    main()
