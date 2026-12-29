"""One set of finished pages that the user ranks, in the blind pages that the command line uses."""

from __future__ import annotations

import threading
import traceback

from openskillsbench import runs, sandbox
from openskillsbench.app.comparison import FAULT
from openskillsbench.designs import judging
from openskillsbench.designs.choices import load_choices
from openskillsbench.model import BriefSet, UserError
from openskillsbench.report import write_results
from openskillsbench.tasks import load_task


class Ranking:
    """Its pages stay open until the user asks who made what, or the app is closed."""

    def __init__(self, run: runs.Run, back: str) -> None:
        self.address = ""
        self.problem: UserError | None = None
        self._run = run
        self._back = back
        self._stop = threading.Event()
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._work, daemon=True)

    @property
    def is_over(self) -> bool:
        return not self._thread.is_alive()

    @property
    def is_writing(self) -> bool:
        """The choices are made, and the results are not ready yet."""
        return not self.is_over and load_choices(self._run).is_revealed

    def open(self, seconds: float) -> str:
        """Start it, and wait until its pages can be shown. Gives their address."""
        self._thread.start()
        self._ready.wait(seconds)
        if self.problem:
            raise self.problem
        return self.address

    def stop(self) -> None:
        self._stop.set()

    def wait(self, seconds: float) -> None:
        self._thread.join(seconds)

    def _work(self) -> None:
        try:
            self._rank()
        except UserError as error:
            self.problem = error
        except Exception:
            traceback.print_exc()
            self.problem = FAULT
        finally:
            self._ready.set()
            self._stop.set()

    def _rank(self) -> None:
        run = self._run
        task = load_task(run.settings.task, run.settings.problems)
        if not isinstance(task, BriefSet):
            raise UserError("This run has no pages to rank.")
        if run.task_fingerprint != task.fingerprint:
            raise UserError("The briefs have changed since these pages were made.")
        sandbox.check_docker()
        with runs.hold(run):
            judging.serve(run, task, self._show, back=self._back, stop=self._stop)
            if load_choices(run).is_revealed:
                write_results(run, task)

    def _show(self, address: str) -> None:
        self.address = address
        self._ready.set()
