"""Repeat a run with other random draws to show how far the headline can move."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np

from simulation.domain.agent import ConsumerAgent
from simulation.engine import SimulationConfig, SimulationEngine, SimulationResult, logit
from simulation.evaluation.models import ProductEvaluation
from simulation.market.dynamics import MarketConfig
from simulation.product.knowledge import ProductKnowledge

# Asking the model twice about the same person gave answers that agreed at about
# r = 0.75, and the overall average moved by about one point.
MODEL_PERSON_SD = 0.35
MODEL_SHARED_SD = 0.15
# A small local model disagrees with itself and with larger ones far more.
LOCAL_PERSON_SD = 0.70
LOCAL_SHARED_SD = 0.45


@dataclass(frozen=True, slots=True)
class Outcome:
    """Final state per consumer: interest, heard of it, bought it."""

    intent: np.ndarray
    aware: np.ndarray
    bought: np.ndarray
    # Expected number of buyers as a share, which varies less than who bought.
    expected: float = 0.0


@dataclass(frozen=True, slots=True)
class Range:
    low: float
    middle: float
    high: float


@dataclass(frozen=True, slots=True)
class UncertaintyResult:
    runs: int
    intent: Range
    aware: Range
    buyers: Range


def outcome_of(result: SimulationResult) -> Outcome:
    states = [agent.state for agent in result.population]
    return Outcome(
        intent=np.asarray([state.purchase_intent for state in states]),
        aware=np.asarray([state.aware for state in states], dtype=float),
        bought=np.asarray([state.adopted for state in states], dtype=float),
        expected=(
            result.market.expected_buyers / len(states) if result.market is not None else 0.0
        ),
    )


def answer_groups(
    population: list[ConsumerAgent], evaluation: ProductEvaluation | None
) -> np.ndarray:
    """Which answer each person rests on.

    People matched to one panellist share that answer, so together they are one piece of
    evidence, not many. Every range on the results page counts them that way.
    """
    verdicts = evaluation.verdicts if evaluation is not None else {}
    keys = []
    for agent in population:
        verdict = verdicts.get(agent.agent_id)
        donor = verdict.donor_id if verdict is not None else None
        keys.append(agent.agent_id if donor is None else donor)
    return np.unique(np.asarray(keys), return_inverse=True)[1]


def run_replicate(
    product: ProductKnowledge,
    population: list[ConsumerAgent],
    config: SimulationConfig,
    evaluation: ProductEvaluation | None,
    market: MarketConfig | None,
    index: int,
) -> Outcome:
    """Top-level so that worker processes can import it."""
    seed = (config.seed + 7919 * (index + 1)) % 2_147_483_647
    result = SimulationEngine().run(
        product,
        population,
        replace(config, seed=seed, checkpoint_limit=1, outcome_only=True),
        evaluation=_vary_answers(evaluation, seed),
        market=market,
    )
    return outcome_of(result)


def _vary_answers(
    evaluation: ProductEvaluation | None, seed: int
) -> ProductEvaluation | None:
    if evaluation is None or not evaluation.verdicts:
        return evaluation
    rng = np.random.default_rng([seed, 0x5EED])
    local = evaluation.provider == "ollama"
    shared = float(rng.normal(0.0, LOCAL_SHARED_SD if local else MODEL_SHARED_SD))
    own = {
        agent_id: float(rng.normal(0.0, LOCAL_PERSON_SD if local else MODEL_PERSON_SD))
        for agent_id, verdict in evaluation.verdicts.items()
        if verdict.donor_id is None
    }
    verdicts = {}
    for agent_id, verdict in evaluation.verdicts.items():
        error = own[agent_id if verdict.donor_id is None else verdict.donor_id]
        value = logit(verdict.buy_probability) + shared + error
        verdicts[agent_id] = replace(verdict, buy_probability=1.0 / (1.0 + math.exp(-value)))
    return replace(evaluation, verdicts=verdicts)


def summarise(
    outcomes: list[Outcome],
    *,
    seed: int,
    groups: np.ndarray | None = None,
    resamples: int = 200,
) -> UncertaintyResult:
    """Pool runs and resample answers, then take the middle 90%.

    ``groups`` comes from ``answer_groups``. Without it every person counts separately.
    """
    rng = np.random.default_rng([seed, 0xB007])
    draws: dict[str, list[np.ndarray]] = {"intent": [], "aware": [], "bought": []}
    for outcome in outcomes:
        size = len(outcome.intent)
        codes = np.arange(size) if groups is None else groups
        count = int(codes.max()) + 1
        members = np.bincount(codes, minlength=count)
        times = rng.multinomial(count, np.full(count, 1.0 / count), size=resamples)
        people = times @ members
        for name in draws:
            totals = np.bincount(codes, weights=getattr(outcome, name), minlength=count)
            draws[name].append(times @ totals / people)

    def spread(name: str) -> Range:
        low, middle, high = np.percentile(np.concatenate(draws[name]), [5, 50, 95])
        return Range(float(low), float(middle), float(high))

    return UncertaintyResult(
        runs=len(outcomes),
        intent=spread("intent"),
        aware=spread("aware"),
        buyers=spread("bought"),
    )
