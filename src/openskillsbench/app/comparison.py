"""One comparison that runs in the background while the pages of the app show how far it is."""

from __future__ import annotations

import threading
import time
import traceback
from enum import StrEnum
from pathlib import Path

from openskillsbench import runs, sandbox
from openskillsbench.compare import Preview, Step, carry_out, connect, started
from openskillsbench.model import Stopped, UserError
from openskillsbench.report import write_results

FAULT = UserError(
    "This is a fault in openskillsbench, not something you did. What is finished is saved. "
    "The terminal where you started the app shows the details."
)


class Phase(StrEnum):
    PREPARING = "preparing"
    RUNNING = "running"
    STOPPING = "stopping"
    WRITING = "writing"
    DONE = "done"
    STOPPED = "stopped"
    FAILED = "failed"


OVER = (Phase.DONE, Phase.STOPPED, Phase.FAILED)


class Comparison:
    """Only its own thread changes it. The pages read it, and can ask it to stop."""

    def __init__(self, root: Path, plan: Preview, key: str | None) -> None:
        self.plan = plan
        self.key = key
        self.run = plan.found
        self.done = plan.done
        self.steps: tuple[Step, ...] = ()
        self.problem: UserError | None = None
        self.try_started = 0.0
        self._root = root
        self._phase = Phase.PREPARING
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._work, daemon=True)

    @property
    def size(self) -> int:
        return self.plan.done + self.plan.left

    @property
    def phase(self) -> Phase:
        phase = self._phase
        return Phase.STOPPING if self._stop.is_set() and phase not in OVER else phase

    @property
    def is_over(self) -> bool:
        return self._phase in OVER

    @property
    def spent_usd(self) -> float:
        return runs.spent(self.run) if self.run else 0.0

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def wait(self, seconds: float) -> None:
        self._thread.join(seconds)

    def _work(self) -> None:
        try:
            self._phase = self._compare()
        except UserError as error:
            self._fail(error)
        except Exception:
            traceback.print_exc()
            self._fail(FAULT)

    def _fail(self, problem: UserError) -> None:
        self.problem = problem
        self._phase = Phase.FAILED

    def _compare(self) -> Phase:
        order, only = self.plan.order, self.plan.only
        with (
            connect(order, order.task, self.key) as (model, key),
            started(self._root, order, self.plan.found, key) as run,
        ):
            self.run = run
            self.try_started = time.monotonic()
            self._phase = Phase.RUNNING
            try:
                for step in carry_out(run, order.task, model, key, only, self._stop):
                    self.steps = (*self.steps, step)
                    self.done = step.done
                    self.try_started = time.monotonic()
            except Stopped:
                sandbox.remove_leftovers(run.id)
                return Phase.STOPPED
            self._phase = Phase.WRITING
            write_results(run, order.task, key)
        return Phase.DONE
