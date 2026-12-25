"""How much of the difference between people each characteristic explains."""

from __future__ import annotations

import math
from dataclasses import dataclass
from itertools import combinations

import numpy as np

from simulation.analytics.segments import consumer_groupings
from simulation.domain.agent import ConsumerAgent
from simulation.engine import logit
from simulation.evaluation.models import ConsumerVerdict

# With fewer answers the split between characteristics is mostly noise.
MINIMUM_ANSWERS = 100


@dataclass(frozen=True, slots=True)
class DriverShare:
    name: str
    share: float


def explain_differences(
    population: list[ConsumerAgent],
    verdicts: dict[int, ConsumerVerdict],
) -> tuple[DriverShare, ...]:
    """Split the explained variance fairly between overlapping characteristics.

    Age, work and family overlap, so the order in which a regression adds them would
    decide who gets the credit. Averaging over every order (Shapley values of adjusted
    R squared) removes that. The shares add up to what is explained; the rest is not
    shown by any of them. Only people who were asked count, since a matched person
    repeats the characteristics of the match.
    """
    asked = [
        agent
        for agent in population
        if not verdicts or (agent.agent_id in verdicts and verdicts[agent.agent_id].direct)
    ]
    if len(asked) < MINIMUM_ANSWERS:
        return ()
    target = np.asarray([logit(agent.state.purchase_intent) for agent in asked])
    if float(target.std()) < 1e-6:
        return ()
    blocks = _blocks(population, asked)
    names = list(blocks)
    explained: dict[frozenset[str], float] = {}
    for count in range(len(names) + 1):
        for chosen in combinations(names, count):
            explained[frozenset(chosen)] = _adjusted_r2([blocks[name] for name in chosen], target)

    total = len(names)
    shares = {}
    for name in names:
        others = [other for other in names if other != name]
        value = 0.0
        for count in range(total):
            weight = (
                math.factorial(count) * math.factorial(total - count - 1) / math.factorial(total)
            )
            for chosen in combinations(others, count):
                without = frozenset(chosen)
                value += weight * (explained[without | {name}] - explained[without])
        shares[name] = max(0.0, value)
    return tuple(
        DriverShare(name, share)
        for name, share in sorted(shares.items(), key=lambda item: -item[1])
    )


def _blocks(
    population: list[ConsumerAgent], asked: list[ConsumerAgent]
) -> dict[str, np.ndarray]:
    blocks = {}
    for name, labels, label_of in consumer_groupings(population):
        codes = np.asarray([labels.index(label_of(agent)) for agent in asked])
        columns = [codes == code for code in np.unique(codes)[1:]]
        if columns:
            blocks[name] = np.column_stack(columns).astype(float)
    blocks["Attitudes"] = np.asarray(
        [
            (
                agent.traits.price_sensitivity,
                agent.traits.technology_adoption,
                agent.traits.risk_tolerance,
                agent.traits.brand_loyalty,
                agent.context.decision.evidence_requirement,
            )
            for agent in asked
        ]
    )
    return blocks


def _adjusted_r2(blocks: list[np.ndarray], target: np.ndarray) -> float:
    if not blocks:
        return 0.0
    rows = len(target)
    design = np.column_stack([np.ones(rows), *blocks])
    fitted, _, rank, _ = np.linalg.lstsq(design, target, rcond=None)
    residual = float(((target - design @ fitted) ** 2).sum())
    spread = float(((target - target.mean()) ** 2).sum())
    if rows <= rank:
        return 0.0
    return 1.0 - (residual / (rows - rank)) / (spread / (rows - 1))
