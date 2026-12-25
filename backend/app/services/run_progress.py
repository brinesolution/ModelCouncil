"""Where a running simulation has got to, and whether somebody asked it to stop."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from threading import Lock

KEEP_SECONDS = 1800


class RunCancelled(Exception):
    """The person stopped the run."""


@dataclass(slots=True)
class RunProgress:
    stage: str = "people"
    done: int = 0
    total: int = 1
    started: float = field(default_factory=time.monotonic)
    cancelled: bool = False

    def report(self, stage: str, done: int = 0, total: int = 1) -> None:
        self.stage, self.done, self.total = stage, done, total

    def check(self) -> None:
        if self.cancelled:
            raise RunCancelled

    @property
    def elapsed_ms(self) -> float:
        return (time.monotonic() - self.started) * 1000


_runs: dict[str, RunProgress] = {}
_lock = Lock()


def start(run_id: str | None) -> RunProgress:
    progress = RunProgress()
    if run_id is not None:
        with _lock:
            old = [key for key, run in _runs.items() if run.elapsed_ms > KEEP_SECONDS * 1000]
            for key in old:
                del _runs[key]
            _runs[run_id] = progress
    return progress


def find(run_id: str) -> RunProgress | None:
    with _lock:
        return _runs.get(run_id)


def finish(run_id: str | None) -> None:
    if run_id is not None:
        with _lock:
            _runs.pop(run_id, None)
