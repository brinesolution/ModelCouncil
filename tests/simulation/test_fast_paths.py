"""The faster code paths must give exactly what the readable ones give."""

import numpy as np

from simulation.audit.logger import detail_sink
from simulation.domain.agent import copy_agents
from simulation.network.affinity_index import SocialAffinityIndex
from simulation.network.social_topology import (
    community_affinity,
    community_overlap,
    explicit_social_layers,
)
from simulation.population.generator import generate_population


def test_affinity_index_equals_the_scalar_functions() -> None:
    agents = generate_population(60, 4)
    index = SocialAffinityIndex(agents)
    rows = np.arange(len(agents))
    for left_row, left in enumerate(agents):
        batch = index.affinities(left_row, rows)
        crosses = index.crosses_community(left_row, rows)
        for right_row, right in enumerate(agents):
            if left_row == right_row:
                continue
            layers, overlap, affinity = index.pair(left.agent_id, right.agent_id)
            assert layers == explicit_social_layers(left, right)
            assert overlap == community_overlap(left, right)
            assert affinity == community_affinity(left, right)
            assert batch[right_row] == affinity
            same_circle = {"occupation", "life_stage"} <= set(overlap)
            assert crosses[right_row] == (not layers and not same_circle)


def test_copied_agents_do_not_share_state_with_the_originals() -> None:
    agents = generate_population(5, 1)
    before = agents[0].state.beliefs.price
    copied = copy_agents(agents)
    assert copied == agents
    copied[0].state.beliefs.price = 0.99
    copied[0].state.aware = False
    assert agents[0].state.beliefs.price == before
    assert agents[0].state.aware is True


def test_detail_sink_drops_only_summary_level_loggers() -> None:
    class Sink:
        def __init__(self, detailed):
            self.detailed = detailed

    summary, full, plain = Sink(False), Sink(True), object()
    assert detail_sink(None) is None
    assert detail_sink(summary) is None
    assert detail_sink(full) is full
    assert detail_sink(plain) is plain
