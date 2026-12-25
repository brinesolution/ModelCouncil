from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from simulation.evaluation.models import PriceTest


@dataclass(frozen=True, slots=True)
class PricePoint:
    price: float
    # Chance of buying against today's price, so 1.2 means 20% more buyers.
    index: float
    index_low: float
    index_high: float
    intent: float
    revenue_per_1000: float
    # How often this price earned the most when the answers were resampled.
    best_share: float
    current: bool


@dataclass(frozen=True, slots=True)
class PriceCurve:
    people: int
    points: tuple[PricePoint, ...]


def build_price_curve(
    test: PriceTest | None, mean_intent: float, *, seed: int, resamples: int = 400
) -> PriceCurve | None:
    if test is None or not test.answers:
        return None
    answers = np.asarray(list(test.answers.values()))
    prices = np.asarray(test.prices)
    totals = answers.sum(axis=0)
    if totals[test.current] <= 0:
        return None
    index = totals / totals[test.current]

    rng = np.random.default_rng([seed, 0x9121CE, 2])
    picks = rng.integers(0, len(answers), size=(resamples, len(answers)))
    sampled = answers[picks].sum(axis=1)
    sampled = sampled[sampled[:, test.current] > 0]
    ratios = sampled / sampled[:, [test.current]]
    low, high = np.percentile(ratios, [5, 95], axis=0)
    winners = np.argmax(ratios * prices, axis=1)
    return PriceCurve(
        people=len(answers),
        points=tuple(
            PricePoint(
                price=float(price),
                index=float(index[position]),
                index_low=float(low[position]),
                index_high=float(high[position]),
                intent=float(min(1.0, mean_intent * index[position])),
                revenue_per_1000=float(1000 * min(1.0, mean_intent * index[position]) * price),
                best_share=float((winners == position).mean()),
                current=position == test.current,
            )
            for position, price in enumerate(prices)
        ),
    )


def intent_change(test: PriceTest | None, factor: float) -> float | None:
    """Change in the chance of buying if the price is multiplied by ``factor``."""
    if test is None or not test.answers:
        return None
    totals = np.asarray(list(test.answers.values())).sum(axis=0)
    prices = np.asarray(test.prices)
    wanted = prices[test.current] * factor
    if totals[test.current] <= 0 or not prices[0] <= wanted <= prices[-1]:
        return None
    return float(np.interp(wanted, prices, totals) / totals[test.current])
