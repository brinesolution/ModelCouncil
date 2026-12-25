"""Who the simulated people are drawn from."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from simulation.population.calibration import PersonPlan

FAMILY_STAGES: tuple[str, ...] = ("baby", "child", "teenager", "grown_up", "none")
BUDGETS: tuple[str, ...] = ("low", "middle", "high")


@dataclass(frozen=True, slots=True)
class Audience:
    """An empty tuple means everybody. Budgets are thirds of all Indian adults."""

    age_min: int = 18
    age_max: int = 120
    work: tuple[str, ...] = ()
    family: tuple[str, ...] = ()
    budget: tuple[str, ...] = ()
    places: tuple[int, ...] = ()

    @property
    def narrows_plans(self) -> bool:
        return bool(
            self.age_min > 18 or self.age_max < 120 or self.work or self.family or self.budget
        )

    def matches(self, plan: PersonPlan) -> bool:
        return (
            self.age_min <= plan.age <= self.age_max
            and (not self.work or plan.activity in self.work)
            and (not self.family or family_stage(plan.youngest_child_age) in self.family)
            and (not self.budget or budget_third(plan.income_score) in self.budget)
        )


class AudienceTooNarrow(ValueError):
    """So few adults match that the group cannot be simulated."""


def family_stage(youngest_child_age: int | None) -> str:
    if youngest_child_age is None:
        return "none"
    if youngest_child_age <= 2:
        return "baby"
    if youngest_child_age <= 11:
        return "child"
    return "teenager" if youngest_child_age < 18 else "grown_up"


def budget_third(income_score: float) -> str:
    # The score is a household spending rank mapped to 0.05-0.95.
    rank = (income_score - 0.05) / 0.90
    return "low" if rank < 1 / 3 else "high" if rank >= 2 / 3 else "middle"
