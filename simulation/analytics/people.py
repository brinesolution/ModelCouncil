"""The whole population as compact columns, enough to replay a launch person by person."""

from __future__ import annotations

from typing import Any

from simulation.analytics.segments import consumer_groupings
from simulation.domain.agent import ConsumerAgent
from simulation.engine import SimulationResult
from simulation.evaluation.models import DRIVERS


def build_people(result: SimulationResult, rounds: int) -> dict[str, Any]:
    if result.market is None:
        raise ValueError("people can only be replayed for a run with a launch market")
    agents = result.population
    position = {agent.agent_id: index for index, agent in enumerate(agents)}
    verdicts = result.evaluation.verdicts if result.evaluation is not None else {}
    heard = [result.market.first_heard.get(agent.agent_id) for agent in agents]

    talks: list[list[int]] = [[] for _ in range(rounds)]
    for entry in result.conversations:
        talks[entry.round_index - 1] += [position[entry.agent_a_id], position[entry.agent_b_id]]

    return {
        "ids": [agent.agent_id for agent in agents],
        **describe_population(agents),
        "first_intents": [
            round(result.initial_intents.get(agent.agent_id, agent.state.purchase_intent), 3)
            for agent in agents
        ],
        "cancelled": [index for index, agent in enumerate(agents) if agent.state.cancelled],
        "asked": [
            index
            for index, agent in enumerate(agents)
            if agent.agent_id in verdicts and verdicts[agent.agent_id].direct
        ],
        "intents": [round(agent.state.purchase_intent, 3) for agent in agents],
        "heard_round": [item[0] if item else None for item in heard],
        "heard_from": [
            None if item is None else -1 if item[1] is None else position[item[1]]
            for item in heard
        ],
        "bought_round": [agent.state.adopted_round for agent in agents],
        "satisfied": [
            agent.state.satisfaction >= 0 if agent.state.satisfaction is not None else None
            for agent in agents
        ],
        "reasons": list(DRIVERS),
        "reason_codes": [
            DRIVERS.index(verdicts[agent.agent_id].driver) if agent.agent_id in verdicts else None
            for agent in agents
        ],
        "quotes": {
            index: verdicts[agent.agent_id].quote
            for index, agent in enumerate(agents)
            if agent.agent_id in verdicts and verdicts[agent.agent_id].quote
        },
        "talks": talks,
    }


def describe_population(agents: list[ConsumerAgent]) -> dict[str, Any]:
    """Who the people are and which groups they fall into, before any launch."""
    occupations, occupation_codes = _encode([agent.occupation for agent in agents])
    _, towns = _encode([agent.context.memberships.city_id for agent in agents])
    groupings = []
    for name, labels, label_of in consumer_groupings(agents):
        code = {label: index for index, label in enumerate(labels)}
        groupings.append(
            {
                "name": name,
                "labels": list(labels),
                "codes": [code[label_of(agent)] for agent in agents],
            }
        )
    return {
        "ages": [agent.age for agent in agents],
        "occupations": occupations,
        "occupation_codes": occupation_codes,
        "child_ages": [agent.context.household.youngest_child_age for agent in agents],
        "groupings": groupings,
        "towns": towns,
    }


def _encode(values: list[str]) -> tuple[list[str], list[int]]:
    codes: dict[str, int] = {}
    encoded = [codes.setdefault(value, len(codes)) for value in values]
    return list(codes), encoded
