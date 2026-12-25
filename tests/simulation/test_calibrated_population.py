import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import pytest

from simulation.population.calibration import load_calibration
from simulation.population.excel_repository import ExcelTraitRepository
from simulation.population.generator import generate_population

DATA = Path(__file__).resolve().parents[2] / "data"
CALIBRATION = DATA / "calibration" / "india_population_2026.json"


@lru_cache
def people():
    return generate_population(
        1500, 8, ExcelTraitRepository(DATA / "traits"), calibration=load_calibration(CALIBRATION)
    )


def test_age_work_and_family_fit_together() -> None:
    for agent in people():
        home = agent.context.household
        if home.activity == "student":
            assert agent.age <= 30 and home.youngest_child_age is None
        if "student" in agent.context.archetype_key:
            assert home.activity == "student"
        if home.youngest_child_age is not None:
            assert agent.age - home.youngest_child_age >= 18
        assert (home.monthly_income_inr is not None) == (home.activity == "worker")
        if home.activity != "worker":
            assert agent.context.memberships.workplace_id is None


def test_income_follows_age_and_matches_the_published_average() -> None:
    raw = json.loads(CALIBRATION.read_text(encoding="utf-8"))
    workers = [agent for agent in people() if agent.context.household.monthly_income_inr]
    income = np.asarray([agent.context.household.monthly_income_inr for agent in workers])
    assert income.mean() == pytest.approx(raw["monthly_earnings_inr"]["mean"], rel=0.1)
    ages = np.asarray([agent.age for agent in workers])
    assert income[ages >= 35].mean() > income[ages < 25].mean() * 1.2


def test_calibrated_population_repeats_for_a_seed() -> None:
    build = lambda: generate_population(  # noqa: E731
        60, 8, ExcelTraitRepository(DATA / "traits"), calibration=load_calibration(CALIBRATION)
    )
    assert build() == build()


def test_shares_that_do_not_add_up_are_rejected(tmp_path) -> None:
    raw = json.loads(CALIBRATION.read_text(encoding="utf-8"))
    raw["activity_by_age"]["bands"][0]["worker"] += 0.2
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError, match="sum to 1"):
        load_calibration(path)
