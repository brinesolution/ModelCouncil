"""Weighted picks for the hot loops."""

from __future__ import annotations

import numpy as np


def pick(rng: np.random.Generator, probabilities: np.ndarray) -> int:
    """The same draw as ``rng.choice(len(p), p=p)`` without its input checks.

    The probabilities must already be positive and sum to one.
    """
    totals = probabilities.cumsum()
    totals /= totals[-1]
    return int(totals.searchsorted(rng.random(), side="right"))
