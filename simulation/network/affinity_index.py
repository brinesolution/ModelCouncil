from __future__ import annotations

import math

import numpy as np

from simulation.domain.agent import ConsumerAgent
from simulation.network.social_topology import (
    _clip01,
    _normalized_key,
    age_band,
    occupation_key,
)

_EXPLICIT_WEIGHTS: tuple[tuple[str, float], ...] = (
    ("household", 0.36),
    ("workplace", 0.24),
    ("local", 0.18),
    ("education", 0.25),
    ("online", 0.14),
)


class SocialAffinityIndex:
    """Pre-encoded social attributes for fast pairwise affinity queries.

    Building a graph compares the same people hundreds of thousands of times. The
    string normalisation is done once here and each comparison is then an integer
    match. Results are bit-for-bit equal to ``community_affinity``,
    ``community_overlap`` and ``explicit_social_layers``.
    """

    def __init__(self, agents: list[ConsumerAgent]) -> None:
        self.row_by_id = {agent.agent_id: row for row, agent in enumerate(agents)}
        memberships = [agent.context.memberships for agent in agents]
        columns = {
            "household": [_normalized_key(m.household_id) for m in memberships],
            "workplace": [_normalized_key(m.workplace_id) for m in memberships],
            "local": [_normalized_key(m.locality_id) for m in memberships],
            "education": [_normalized_key(m.education_id) for m in memberships],
            "city": [_normalized_key(m.city_id) for m in memberships],
            "region": [_normalized_key(m.region_id) for m in memberships],
            "occupation": [occupation_key(agent) for agent in agents],
            "life_stage": [_normalized_key(agent.context.demographic.key) for agent in agents],
            "household_tendency": [
                _normalized_key(agent.context.demographic.household_tendency) for agent in agents
            ],
            "age_band": [age_band(agent) for agent in agents],
        }
        self._codes = {name: _encode(values) for name, values in columns.items()}
        # Language and locale match even when both sides are blank.
        self._codes["language"] = _encode(
            [_normalized_key(agent.primary_language) for agent in agents], blank_matches=True
        )
        self._codes["locale"] = _encode(
            [_normalized_key(agent.locale) for agent in agents], blank_matches=True
        )
        self._lists = {name: codes.tolist() for name, codes in self._codes.items()}

        interests = sorted({key for m in memberships for key in m.online_interest_ids})
        position = {key: index for index, key in enumerate(interests)}
        self._interests = np.zeros((len(agents), max(1, len(interests))), dtype=bool)
        for row, membership in enumerate(memberships):
            for key in membership.online_interest_ids:
                self._interests[row, position[key]] = True
        self._interest_sets = [frozenset(m.online_interest_ids) for m in memberships]

        self._ages = np.asarray([int(agent.age) for agent in agents], dtype=int)
        self._age_list = self._ages.tolist()
        span = int(self._ages.max() - self._ages.min()) if len(agents) else 0
        self._age_proximity = np.asarray(
            [math.exp(-abs(float(gap)) / 12.0) for gap in range(span + 1)], dtype=float
        )

    def _match(self, name: str, row: int, rows: np.ndarray) -> np.ndarray:
        codes = self._codes[name]
        own = codes[row]
        return (codes[rows] == own) if own >= 0 else np.zeros(len(rows), dtype=bool)

    def _online(self, row: int, rows: np.ndarray) -> np.ndarray:
        own = np.flatnonzero(self._interests[row])
        if not own.size:
            return np.zeros(len(rows), dtype=bool)
        return self._interests[rows][:, own].any(axis=1)

    def affinities(self, row: int, rows: np.ndarray) -> np.ndarray:
        """Vectorised ``community_affinity`` of one person against many."""
        rows = np.asarray(rows, dtype=int)
        explicit = 0.36 * self._match("household", row, rows)
        explicit = explicit + 0.24 * self._match("workplace", row, rows)
        explicit = explicit + 0.18 * self._match("local", row, rows)
        explicit = explicit + 0.25 * self._match("education", row, rows)
        explicit = explicit + 0.14 * self._online(row, rows)
        coarse = 0.08 * self._match("occupation", row, rows)
        coarse = coarse + 0.05 * self._match("life_stage", row, rows)
        coarse = coarse + 0.03 * self._match("household_tendency", row, rows)
        coarse = coarse + 0.08 * self._age_proximity[np.abs(self._ages[rows] - self._ages[row])]
        coarse = coarse + 0.05 * self._match("city", row, rows)
        coarse = coarse + 0.02 * self._match("region", row, rows)
        coarse = coarse + 0.04 * self._match("language", row, rows)
        coarse = coarse + 0.02 * self._match("locale", row, rows)
        return np.clip(explicit + coarse, 0.0, 1.0)

    def crosses_community(self, row: int, rows: np.ndarray) -> np.ndarray:
        rows = np.asarray(rows, dtype=int)
        explicit = self._online(row, rows)
        for name in ("household", "workplace", "local", "education"):
            explicit = explicit | self._match(name, row, rows)
        same_circle = self._match("occupation", row, rows) & self._match("life_stage", row, rows)
        return ~explicit & ~same_circle

    def _same(self, name: str, left: int, right: int) -> bool:
        codes = self._lists[name]
        return codes[left] >= 0 and codes[left] == codes[right]

    def pair(self, left_id: int, right_id: int) -> tuple[tuple[str, ...], tuple[str, ...], float]:
        """Explicit layers, all overlaps and affinity for one pair of people."""
        left = self.row_by_id[left_id]
        right = self.row_by_id[right_id]
        layers = [
            name
            for name in ("household", "workplace", "local", "education")
            if self._same(name, left, right)
        ]
        if self._interest_sets[left] & self._interest_sets[right]:
            layers.append("online")
        overlap = list(layers)
        overlap.extend(
            name
            for name in (
                "occupation",
                "life_stage",
                "household_tendency",
                "age_band",
                "city",
                "region",
                "language",
                "locale",
            )
            if self._same(name, left, right)
        )
        present = set(overlap)
        explicit = 0.0
        for name, weight in _EXPLICIT_WEIGHTS:
            explicit = explicit + weight * (name in present)
        proximity = float(self._age_proximity[abs(self._age_list[left] - self._age_list[right])])
        coarse = (
            0.08 * ("occupation" in present)
            + 0.05 * ("life_stage" in present)
            + 0.03 * ("household_tendency" in present)
            + 0.08 * proximity
            + 0.05 * ("city" in present)
            + 0.02 * ("region" in present)
            + 0.04 * ("language" in present)
            + 0.02 * ("locale" in present)
        )
        return tuple(layers), tuple(overlap), _clip01(explicit + coarse)


def _encode(values: list[str], *, blank_matches: bool = False) -> np.ndarray:
    codes: dict[str, int] = {}
    encoded = [
        -1 if (not value and not blank_matches) else codes.setdefault(value, len(codes))
        for value in values
    ]
    return np.asarray(encoded, dtype=np.int64)
