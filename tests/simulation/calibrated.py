"""The real population used by the web app, for tests that need families and incomes."""

from functools import lru_cache
from pathlib import Path

from simulation.population.calibration import load_calibration
from simulation.population.excel_repository import ExcelTraitRepository
from simulation.population.generator import generate_population

ROOT = Path(__file__).resolve().parents[2]


@lru_cache(maxsize=1)
def sources():
    return (
        ExcelTraitRepository(ROOT / "data" / "traits"),
        load_calibration(ROOT / "data" / "calibration" / "india_population_2026.json"),
    )


def calibrated_population(size, seed, audience=None):
    traits, calibration = sources()
    return generate_population(size, seed, traits, calibration=calibration, audience=audience)
