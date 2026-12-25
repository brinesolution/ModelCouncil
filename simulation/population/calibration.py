"""Coherent age, activity, family and income for the synthetic population.

Trait workbooks describe attitudes. On their own they leave age, occupation and
income unrelated, which produced middle-aged students and incomes that ignored age.
This module plans those basics together first, against published figures, and the
trait sampling then runs on top of the plan.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from statistics import NormalDist

import numpy as np

from simulation.population.audience import Audience, AudienceTooNarrow
from simulation.population.trait_repository import TraitCatalog, TraitValue

_NORMAL = NormalDist()

NON_WORKING_OCCUPATIONS: dict[str, TraitValue] = {
    "homemaker": TraitValue(
        "homemaker", "Homemaker", 1.0, {"tech_exposure": 0.45, "time_pressure": 0.55}
    ),
    "seeking_work": TraitValue(
        "seeking_work", "Looking for work", 1.0, {"tech_exposure": 0.62, "time_pressure": 0.35}
    ),
    "retired": TraitValue(
        "retired", "Retired", 1.0, {"tech_exposure": 0.32, "time_pressure": 0.20}
    ),
}

ACTIVITIES: tuple[str, ...] = ("student", "worker", "homemaker", "seeking_work", "retired")


@dataclass(frozen=True, slots=True)
class PopulationCalibration:
    ages: tuple[int, ...]
    age_weights: tuple[float, ...]
    activity_by_age: dict[int, tuple[float, ...]]
    ever_parent_share: float
    youngest_birth_mean: float
    youngest_birth_sd: float
    minimum_birth_age: int
    earnings_mean: float
    earnings_log_sd: float
    spend_mean: float
    spend_log_sd: float


@dataclass(frozen=True, slots=True)
class PersonPlan:
    age: int
    activity: str
    demographic: TraitValue | None
    occupation: TraitValue
    youngest_child_age: int | None
    monthly_income_inr: float | None
    household_spend_per_person_inr: float
    income_score: float


def load_calibration(path: Path) -> PopulationCalibration:
    raw = json.loads(path.read_text(encoding="utf-8"))
    low, high = (int(value) for value in raw["age_range"])
    ages = tuple(range(low, high + 1))

    def band(bands: list[dict], age: int) -> dict:
        for item in bands:
            if item["min"] <= age <= item["max"]:
                return item
        raise ValueError(f"calibration has no band for age {age}")

    age_bands = raw["age_share_percent"]["bands"]
    weights = []
    for age in ages:
        item = band(age_bands, age)
        weights.append(float(item["share"]) / (item["max"] - item["min"] + 1))
    total = sum(weights)

    activity: dict[int, tuple[float, ...]] = {}
    for age in ages:
        item = band(raw["activity_by_age"]["bands"], age)
        shares = [float(item[name]) for name in ACTIVITIES]
        if min(shares) < 0 or abs(sum(shares) - 1.0) > 1e-6:
            raise ValueError(f"activity shares for age {age} must sum to 1")
        activity[age] = tuple(shares)

    children = raw["children"]
    return PopulationCalibration(
        ages=ages,
        age_weights=tuple(weight / total for weight in weights),
        activity_by_age=activity,
        ever_parent_share=float(children["ever_parent_share"]),
        youngest_birth_mean=float(children["age_at_youngest_birth_mean"]),
        youngest_birth_sd=float(children["age_at_youngest_birth_sd"]),
        minimum_birth_age=int(children["minimum_age_at_birth"]),
        earnings_mean=float(raw["monthly_earnings_inr"]["mean"]),
        earnings_log_sd=float(raw["monthly_earnings_inr"]["log_sd"]),
        spend_mean=float(raw["household_spend_per_person_inr"]["mean"]),
        spend_log_sd=float(raw["household_spend_per_person_inr"]["log_sd"]),
    )


def plan_population(
    size: int,
    seed: int,
    catalog: TraitCatalog,
    calibration: PopulationCalibration,
) -> list[PersonPlan]:
    rng = np.random.default_rng([seed, 0x9A7E])
    ages = rng.choice(calibration.ages, size=size, p=calibration.age_weights)
    demographics = (
        catalog.category("demographics") if catalog.has_category("demographics") else ()
    )
    workers = tuple(
        value for value in catalog.category("occupations") if value.key != "student"
    )
    student = next(
        (value for value in catalog.category("occupations") if value.key == "student"),
        TraitValue("student", "Student", 1.0, {"tech_exposure": 0.78, "time_pressure": 0.52}),
    )

    drafts = []
    for raw_age in ages:
        age = int(raw_age)
        activity = ACTIVITIES[int(rng.choice(len(ACTIVITIES), p=calibration.activity_by_age[age]))]
        child_age = _youngest_child_age(rng, age, activity, calibration)
        if activity == "student":
            occupation = student
        elif activity == "worker":
            occupation = _weighted(
                rng, workers, lambda value: float(_attribute(value, "min_age", 18) <= age)
            )
        else:
            occupation = NON_WORKING_OCCUPATIONS[activity]
        demographic = (
            _weighted(
                rng,
                demographics,
                lambda value: _demographic_fit(value, age, activity, child_age, occupation.key),
            )
            if demographics
            else None
        )
        # A higher standing means better-paid work and more years of earning.
        job_level = (
            (_attribute(occupation, "income_min", 0.2) + _attribute(occupation, "income_max", 0.7))
            / 2.0
            if activity == "worker"
            else None
        )
        drafts.append((age, activity, demographic, occupation, child_age, job_level))

    earning_rank = _ranks(
        [
            3.2 * (level - 0.5) + _experience(age) + float(rng.normal(0.0, 0.62))
            if level is not None
            else None
            for age, _, _, _, _, level in drafts
        ]
    )
    # Household spending follows a worker's own pay in part, since most Indian
    # households pool several earners.
    household_rank = _ranks(
        [
            0.75 * _NORMAL.inv_cdf(rank) + float(rng.normal(0.0, 0.66))
            if rank is not None
            else (-0.45 if draft[1] == "seeking_work" else 0.0) + float(rng.normal(0.0, 1.0))
            for rank, draft in zip(earning_rank, drafts, strict=True)
        ]
    )

    plans = []
    for draft, earned, household in zip(drafts, earning_rank, household_rank, strict=True):
        age, activity, demographic, occupation, child_age, _ = draft
        plans.append(
            PersonPlan(
                age=age,
                activity=activity,
                demographic=demographic,
                occupation=occupation,
                youngest_child_age=child_age,
                monthly_income_inr=(
                    round(
                        _lognormal(earned, calibration.earnings_mean, calibration.earnings_log_sd),
                        -2,
                    )
                    if earned is not None
                    else None
                ),
                household_spend_per_person_inr=round(
                    _lognormal(household, calibration.spend_mean, calibration.spend_log_sd), -2
                ),
                income_score=0.05 + 0.90 * household,
            )
        )
    return plans


_FIRST_POOL = 4_000
_LARGEST_POOL = 60_000


def plan_audience(
    size: int,
    seed: int,
    catalog: TraitCatalog,
    calibration: PopulationCalibration,
    audience: Audience,
) -> list[PersonPlan]:
    """Plan people from one part of the country.

    A national pool is planned first and then filtered, so incomes, jobs and
    families keep the relations they have in the whole population.
    """
    if not audience.narrows_plans:
        return plan_population(size, seed, catalog, calibration)
    pool_size = max(_FIRST_POOL, 2 * size)
    while True:
        pool = plan_population(pool_size, seed, catalog, calibration)
        chosen = [plan for plan in pool if audience.matches(plan)]
        if len(chosen) >= size:
            return chosen[:size]
        share = len(chosen) / len(pool)
        needed = int(1.25 * size / share) + 200 if share else _LARGEST_POOL + 1
        if needed > _LARGEST_POOL or needed <= pool_size:
            break
        pool_size = needed
    raise AudienceTooNarrow(
        f"Only about {share:.1%} of adults match this audience, which is too few for "
        f"{size:,} people. Widen the audience or ask fewer people."
    )


def audience_share(
    seed: int, catalog: TraitCatalog, calibration: PopulationCalibration, audience: Audience
) -> float:
    """About how much of the adult population this audience is, before any place filter."""
    if not audience.narrows_plans:
        return 1.0
    pool = plan_population(_FIRST_POOL, seed, catalog, calibration)
    return sum(audience.matches(plan) for plan in pool) / len(pool)


def archetype_fit(archetype: TraitValue, plan: PersonPlan) -> float:
    """Keep archetypes that name a life situation away from people not in it."""
    key = archetype.key
    if "student" in key:
        return 2.5 if plan.activity == "student" else 0.0
    if "parent" in key:
        return 1.6 if plan.youngest_child_age is not None and plan.youngest_child_age < 18 else 0.0
    if "family" in key and plan.demographic is not None:
        return 0.3 if "single" in _tendency(plan.demographic) else 1.0
    if "professional" in key:
        return 1.3 if plan.activity == "worker" else 0.25
    return 1.0


def _youngest_child_age(
    rng: np.random.Generator,
    age: int,
    activity: str,
    calibration: PopulationCalibration,
) -> int | None:
    ever_parent = rng.random() < calibration.ever_parent_share
    birth_age = rng.normal(calibration.youngest_birth_mean, calibration.youngest_birth_sd)
    birth_age = max(calibration.minimum_birth_age, int(round(birth_age)))
    if not ever_parent or activity == "student" or birth_age > age:
        return None
    return age - birth_age


def _demographic_fit(
    value: TraitValue,
    age: int,
    activity: str,
    child_age: int | None,
    occupation_key: str,
) -> float:
    low = int(_attribute(value, "age_min", 18))
    high = int(_attribute(value, "age_max", 120))
    # The youngest working profile starts at 19; let it cover 18-year-olds too.
    if not low - 1 <= age <= high:
        return 0.0
    if (activity == "student") != ("student" in value.key) and age <= 24:
        return 0.0
    # Spread each profile over its own age range so wide ranges do not dominate.
    weight = 1.0 / (high - low + 1)
    tendency = _tendency(value)
    minor_child = child_age is not None and child_age < 18
    if "children" in tendency:
        weight *= 2.5 if minor_child else 0.0
    # Poor matches stay possible only when nothing better covers this age.
    if "single" in tendency and (minor_child or activity == "homemaker"):
        weight *= 0.001
    if "professional" in value.key and activity != "worker":
        weight *= 0.001
    if "worker" in value.key and activity not in {"worker", "seeking_work"}:
        weight *= 0.01
    if "business" in value.key:
        weight *= 5.0 if occupation_key == "entrepreneur" else 0.35
    return weight


def _weighted(rng, values, fit) -> TraitValue:
    weights = np.asarray([value.probability * fit(value) for value in values], dtype=float)
    if weights.sum() <= 0:
        weights = np.asarray([value.probability for value in values], dtype=float)
    return values[int(rng.choice(len(values), p=weights / weights.sum()))]


def _ranks(values: list[float | None]) -> list[float | None]:
    present = [index for index, value in enumerate(values) if value is not None]
    order = sorted(present, key=lambda index: (values[index], index))
    ranks: list[float | None] = [None] * len(values)
    for position, index in enumerate(order):
        ranks[index] = (position + 0.5) / len(order)
    return ranks


def _experience(age: int) -> float:
    return -0.9 * ((min(age, 62) - 47) / 27.0) ** 2


def _lognormal(rank: float, mean: float, log_sd: float) -> float:
    location = float(np.log(mean)) - 0.5 * log_sd * log_sd
    return float(np.exp(location + log_sd * _NORMAL.inv_cdf(rank)))


def _tendency(value: TraitValue) -> str:
    return str(value.attributes.get("household_tendency", "")).lower()


def _attribute(value: TraitValue, key: str, default: float) -> float:
    try:
        return float(value.attributes.get(key, default))
    except (TypeError, ValueError):
        return default
