"""Hold every answer to what the person could actually pay.

Models read an income and still give a household on Rs 30,000 a month a real chance of
buying a watch for Rs 2,40,000. The limits here are assumptions, not fitted to sales.
"""

from __future__ import annotations

import math
from dataclasses import replace

from simulation.domain.agent import ConsumerAgent
from simulation.evaluation.models import ConsumerVerdict

# A household spends about this many people's worth of money in a month.
HOUSEHOLD_SIZE = 3.5
# Prices up to this many months of household money are left to the model.
FREE_MONTHS = 1.0
STRENGTH = 1.3


def monthly_means(agent: ConsumerAgent) -> float | None:
    home = agent.context.household
    amounts = [value for value in (home.monthly_income_inr,) if value]
    if home.spend_per_person_inr:
        amounts.append(HOUSEHOLD_SIZE * home.spend_per_person_inr)
    return max(amounts) if amounts else None


def affordability_factor(price: float | None, billing: str, means: float | None) -> float:
    """Multiplier on the odds of buying: 1 when affordable, falling as the price grows."""
    if not price or not means:
        return 1.0
    # People weigh a subscription as about three months of payments.
    outlay = price * 3 if billing == "monthly" else price
    months = outlay / means
    return 1.0 if months <= FREE_MONTHS else (FREE_MONTHS / months) ** STRENGTH


def limit_by_means(
    population: list[ConsumerAgent],
    verdicts: dict[int, ConsumerVerdict],
    *,
    price: float | None,
    billing: str,
) -> dict[int, ConsumerVerdict]:
    result = dict(verdicts)
    for agent in population:
        verdict = result.get(agent.agent_id)
        factor = affordability_factor(price, billing, monthly_means(agent))
        if verdict is None or factor >= 1.0:
            continue
        chance = min(0.999, verdict.buy_probability)
        odds = factor * chance / (1.0 - chance)
        limited = odds / (1.0 + odds)
        result[agent.agent_id] = replace(
            verdict,
            buy_probability=limited if math.isfinite(limited) else 0.0,
            # Someone priced out is decided by the price, whatever the model said.
            driver="price" if factor < 0.4 and verdict.need >= 0.2 else verdict.driver,
            beliefs={
                **verdict.beliefs,
                "price": min(verdict.beliefs["price"], 1.0 - 2.0 * (1.0 - factor)),
            },
        )
    return result
