"""Run the same launch with one thing changed, to show what the result depends on."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np

from simulation.analytics.price_curve import intent_change
from simulation.analytics.uncertainty import Outcome, run_replicate
from simulation.domain.agent import ConsumerAgent
from simulation.engine import SimulationConfig, logit
from simulation.evaluation.models import ProductEvaluation
from simulation.market.dynamics import MarketConfig
from simulation.product.knowledge import ProductKnowledge

# Enough people for a steady comparison, few enough to run many versions quickly.
PEOPLE = 400
REPEATS = 3


@dataclass(frozen=True, slots=True)
class Scenario:
    key: str
    config: SimulationConfig
    market: MarketConfig
    intent_factor: float = 1.0


@dataclass(frozen=True, slots=True)
class ScenarioResult:
    key: str
    buyers: float
    aware: float
    # Change against the unchanged launch, in shares of all people.
    change: float
    change_low: float
    change_high: float


@dataclass(frozen=True, slots=True)
class WhatIfResult:
    people: int
    repeats: int
    base_buyers: float
    base_aware: float
    scenarios: tuple[ScenarioResult, ...]


def build_scenarios(
    config: SimulationConfig, market: MarketConfig, evaluation: ProductEvaluation | None
) -> list[Scenario]:
    scenarios = [
        Scenario("base", config, market),
        Scenario("no_talk", replace(config, initiator_rate=0.0), market),
        Scenario(
            "more_talk", replace(config, initiator_rate=min(1.0, 2 * config.initiator_rate)), market
        ),
        Scenario(
            "fewer_adverts",
            config,
            replace(market, advertising_reach=0.5 * market.advertising_reach),
        ),
        Scenario(
            "more_adverts",
            config,
            replace(market, advertising_reach=min(0.95, market.advertising_reach + 0.25)),
        ),
        Scenario("no_reviews", config, replace(market, review_rate=0.0)),
    ]
    test = evaluation.price_test if evaluation is not None else None
    for key, factor in (("cheaper", 0.8), ("dearer", 1.25)):
        change = intent_change(test, factor)
        if change is not None:
            scenarios.append(Scenario(key, config, market, change))
    return scenarios


def run_scenario(
    product: ProductKnowledge,
    population: list[ConsumerAgent],
    scenario: Scenario,
    evaluation: ProductEvaluation | None,
    index: int,
) -> tuple[float, float]:
    """Expected buyers and awareness. The same index gives every scenario the same luck."""
    outcome: Outcome = run_replicate(
        product,
        population,
        scenario.config,
        _scale_intent(evaluation, scenario.intent_factor),
        scenario.market,
        index,
    )
    return outcome.expected, float(outcome.aware.mean())


def _scale_intent(
    evaluation: ProductEvaluation | None, factor: float
) -> ProductEvaluation | None:
    if evaluation is None or factor == 1.0:
        return evaluation
    verdicts = {}
    for agent_id, verdict in evaluation.verdicts.items():
        value = logit(verdict.buy_probability) + math.log(max(factor, 0.01))
        verdicts[agent_id] = replace(verdict, buy_probability=1.0 / (1.0 + math.exp(-value)))
    return replace(evaluation, verdicts=verdicts)


def compare(
    keys: list[str], outcomes: dict[tuple[str, int], tuple[float, float]], people: int, repeats: int
) -> WhatIfResult:
    base = np.asarray([outcomes["base", index] for index in range(repeats)])
    results = []
    for key in keys:
        if key == "base":
            continue
        runs = np.asarray([outcomes[key, index] for index in range(repeats)])
        gaps = runs[:, 0] - base[:, 0]
        results.append(
            ScenarioResult(
                key=key,
                buyers=float(runs[:, 0].mean()),
                aware=float(runs[:, 1].mean()),
                change=float(gaps.mean()),
                change_low=float(gaps.min()),
                change_high=float(gaps.max()),
            )
        )
    return WhatIfResult(
        people=people,
        repeats=repeats,
        base_buyers=float(base[:, 0].mean()),
        base_aware=float(base[:, 1].mean()),
        scenarios=tuple(sorted(results, key=lambda item: -abs(item.change))),
    )
