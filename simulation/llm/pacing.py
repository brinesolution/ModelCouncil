"""Hold requests back so that a free service never has to refuse them."""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable
from threading import Lock

# A little over a minute, because the service measures with its own clock.
WINDOW_SECONDS = 61.0


class RequestPacer:
    """Allows a burst of ``per_minute`` requests, then spaces out the rest.

    Runs work in different threads and event loops, so this hands out waiting times
    instead of doing the waiting.
    """

    def __init__(self, per_minute: int, clock: Callable[[], float] = time.monotonic) -> None:
        self.per_minute = max(1, per_minute)
        self._clock = clock
        self._starts: deque[float] = deque(maxlen=self.per_minute)
        self._lock = Lock()

    def reserve(self) -> float:
        """Take the next place and return the seconds to wait for it."""
        with self._lock:
            now = self._clock()
            full = len(self._starts) == self.per_minute
            start = max(now, self._starts[0] + WINDOW_SECONDS) if full else now
            self._starts.append(start)
            return start - now


_pacers: dict[str, RequestPacer] = {}
_pacers_lock = Lock()


def shared_pacer(name: str, per_minute: int) -> RequestPacer:
    """One pacer per model for the whole server, because the limit is shared too."""
    with _pacers_lock:
        pacer = _pacers.get(name)
        if pacer is None or pacer.per_minute != per_minute:
            pacer = _pacers[name] = RequestPacer(per_minute)
        return pacer
