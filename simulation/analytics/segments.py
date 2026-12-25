from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, replace
from statistics import NormalDist

import numpy as np

from simulation.domain.agent import ConsumerAgent
from simulation.evaluation.models import ConsumerVerdict

SMALL_SAMPLE = 30


@dataclass(frozen=True, slots=True)
class SegmentResult:
    dimension: str
    label: str
    size: int
    mean_intent: float
    intent_low: float
    intent_high: float
    aware_share: float
    buyer_share: float
    main_reason: str | None
    small_sample: bool
    # Separate answers behind this group. Matched people share one.
    answers: int = 0
    # "above" or "below" when the gap to everybody else is larger than chance explains.
    difference: str | None = None


@dataclass(frozen=True, slots=True)
class ReasonGroup:
    driver: str
    leaning: str
    share: float
    mean_intent: float
    quotes: tuple[str, ...]


def consumer_groupings(
    population: list[ConsumerAgent],
) -> list[tuple[str, tuple[str, ...], Callable[[ConsumerAgent], str]]]:
    """Every way the results divide people: name, labels in order, label of a person."""
    calibrated = any(agent.context.household.activity for agent in population)
    dimensions: list[tuple[str, tuple[str, ...], Callable[[ConsumerAgent], str]]] = [
        ("Age", ("18-24", "25-34", "35-44", "45-59", "60+"), _age_label),
        ("Budget", ("Lowest third", "Middle third", "Highest third"), _budget_labeller(population)),
    ]
    if calibrated:
        dimensions[1:1] = [
            ("Work", ("Student", "Working", "Homemaker", "Looking for work", "Retired"), _work_label),
            (
                "Family",
                (
                    "Baby or toddler (0-2)",
                    "Child (3-11)",
                    "Teenager (12-17)",
                    "Grown-up children",
                    "No children",
                ),
                _family_label,
            ),
        ]
    dimensions.append(("Place", ("Big city", "Mid-size city", "Small town"), _place_label))
    return dimensions


def build_segments(
    population: list[ConsumerAgent],
    verdicts: dict[int, ConsumerVerdict],
) -> list[SegmentResult]:
    results: list[SegmentResult] = []
    for dimension, order, labeller in consumer_groupings(population):
        groups: dict[str, list[ConsumerAgent]] = defaultdict(list)
        for agent in population:
            groups[labeller(agent)].append(agent)
        results.extend(
            _segment(dimension, label, groups[label], verdicts) for label in order if groups[label]
        )
    return _mark_clear_differences(results, population, verdicts)


def _mark_clear_differences(
    segments: list[SegmentResult],
    population: list[ConsumerAgent],
    verdicts: dict[int, ConsumerVerdict],
) -> list[SegmentResult]:
    """Compare each group with everybody outside it.

    Many groups are tested at once, so the Benjamini-Hochberg rule keeps the share of
    false alarms among the marked groups near 5%.
    """
    labellers = {name: labeller for name, _, labeller in consumer_groupings(population)}
    tests: list[tuple[float, int, str]] = []
    for index, segment in enumerate(segments):
        label_of = labellers[segment.dimension]
        inside = [agent for agent in population if label_of(agent) == segment.label]
        outside = [agent for agent in population if label_of(agent) != segment.label]
        if len(outside) < 2 or segment.answers < 8:
            continue
        mean_in, error_in, _ = _mean_and_error(inside, verdicts)
        mean_out, error_out, _ = _mean_and_error(outside, verdicts)
        error = math.hypot(error_in, error_out)
        if error <= 0:
            continue
        z = (mean_in - mean_out) / error
        tests.append((2 * (1 - NormalDist().cdf(abs(z))), index, "above" if z > 0 else "below"))
    tests.sort()
    passed = max(
        (rank for rank, (p, _, _) in enumerate(tests, 1) if p <= 0.05 * rank / len(tests)),
        default=0,
    )
    marked = list(segments)
    for _, index, side in tests[:passed]:
        marked[index] = replace(marked[index], difference=side)
    return marked


def _mean_and_error(
    members: list[ConsumerAgent], verdicts: dict[int, ConsumerVerdict]
) -> tuple[float, float, int]:
    """Group average, its standard error, and how many separate answers it rests on."""
    values = np.asarray([agent.state.purchase_intent for agent in members])
    mean = float(values.mean())
    totals: dict[int, float] = defaultdict(float)
    for agent, value in zip(members, values, strict=True):
        verdict = verdicts.get(agent.agent_id)
        donor = verdict.donor_id if verdict is not None else None
        totals[agent.agent_id if donor is None else donor] += value - mean
    answers = len(totals)
    if answers < 2:
        return mean, 0.5 / 1.645, answers
    squares = sum(total * total for total in totals.values())
    return mean, math.sqrt(squares * answers / (answers - 1)) / len(members), answers


def _segment(
    dimension: str,
    label: str,
    members: list[ConsumerAgent],
    verdicts: dict[int, ConsumerVerdict],
) -> SegmentResult:
    size = len(members)
    mean, error, answers = _mean_and_error(members, verdicts)
    # 90% interval for the group average. It covers who was asked, nothing more.
    margin = 1.645 * error
    drivers = Counter(
        verdicts[agent.agent_id].driver for agent in members if agent.agent_id in verdicts
    )
    return SegmentResult(
        dimension=dimension,
        label=label,
        size=size,
        mean_intent=mean,
        intent_low=max(0.0, mean - margin),
        intent_high=min(1.0, mean + margin),
        aware_share=sum(agent.state.aware for agent in members) / size,
        buyer_share=sum(agent.state.adopted for agent in members) / size,
        main_reason=drivers.most_common(1)[0][0] if drivers else None,
        small_sample=answers < SMALL_SAMPLE,
        answers=answers,
    )


def build_reasons(
    population: list[ConsumerAgent],
    verdicts: dict[int, ConsumerVerdict],
    *,
    quotes_per_group: int = 3,
) -> list[ReasonGroup]:
    groups: dict[tuple[str, str], list[ConsumerAgent]] = defaultdict(list)
    for agent in population:
        verdict = verdicts.get(agent.agent_id)
        if verdict is None:
            continue
        score = verdict.need - 0.5 if verdict.driver == "need" else verdict.beliefs[verdict.driver]
        groups[(verdict.driver, "for" if score > 0 else "against")].append(agent)
    total = sum(len(members) for members in groups.values())
    results = []
    for (driver, leaning), members in groups.items():
        # Show the people for whom the reason is strongest in its own direction.
        ranked = sorted(
            members,
            key=lambda agent: (
                -verdicts[agent.agent_id].buy_probability
                if leaning == "for"
                else verdicts[agent.agent_id].buy_probability,
                agent.agent_id,
            ),
        )
        quotes = [
            verdicts[agent.agent_id].quote for agent in ranked if verdicts[agent.agent_id].quote
        ]
        results.append(
            ReasonGroup(
                driver=driver,
                leaning=leaning,
                share=len(members) / total,
                mean_intent=sum(agent.state.purchase_intent for agent in members) / len(members),
                quotes=tuple(dict.fromkeys(quotes))[:quotes_per_group],
            )
        )
    return sorted(results, key=lambda item: (-item.share, item.driver, item.leaning))


def _age_label(agent: ConsumerAgent) -> str:
    for limit, label in ((25, "18-24"), (35, "25-34"), (45, "35-44"), (60, "45-59")):
        if agent.age < limit:
            return label
    return "60+"


def _work_label(agent: ConsumerAgent) -> str:
    return {
        "student": "Student",
        "worker": "Working",
        "homemaker": "Homemaker",
        "seeking_work": "Looking for work",
        "retired": "Retired",
    }[agent.context.household.activity or "worker"]


def _family_label(agent: ConsumerAgent) -> str:
    child = agent.context.household.youngest_child_age
    if child is None:
        return "No children"
    if child <= 2:
        return "Baby or toddler (0-2)"
    if child <= 11:
        return "Child (3-11)"
    return "Teenager (12-17)" if child < 18 else "Grown-up children"


def _budget_labeller(population: list[ConsumerAgent]) -> Callable[[ConsumerAgent], str]:
    ordered = sorted(agent.income_score for agent in population)
    low = ordered[len(ordered) // 3]
    high = ordered[(2 * len(ordered)) // 3]
    return lambda agent: (
        "Lowest third"
        if agent.income_score < low
        else "Highest third"
        if agent.income_score >= high
        else "Middle third"
    )


def _place_label(agent: ConsumerAgent) -> str:
    return {1: "Big city", 2: "Mid-size city", 3: "Small town"}[
        agent.context.memberships.city_tier
    ]
