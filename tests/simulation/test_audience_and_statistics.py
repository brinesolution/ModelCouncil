from dataclasses import replace

import numpy as np
import pytest

from simulation.analytics.drivers import explain_differences
from simulation.analytics.segments import build_segments
from simulation.analytics.uncertainty import Outcome, answer_groups, summarise
from simulation.analytics.what_if import build_scenarios, compare, run_scenario
from simulation.engine import SimulationConfig, SimulationEngine
from simulation.evaluation.models import ConsumerVerdict, PriceTest, ProductEvaluation
from simulation.market.dynamics import LaunchMarket, MarketConfig
from simulation.population.audience import Audience, AudienceTooNarrow
from simulation.population.calibration import audience_share
from simulation.product.knowledge import ProductKnowledge
from simulation.product.semantic_profile import build_product_semantic_profile
from tests.simulation.calibrated import calibrated_population, sources

PRODUCT = ProductKnowledge("BoilPro", "A steel kettle that boils in four minutes.", "Kitchen", 899)
CONFIG = SimulationConfig(rounds=8, seed=3, k=8)


def verdicts_for(population, chance, *, asked=None):
    """``chance(agent)`` for everybody asked; the rest borrow from the first person."""
    beliefs = dict.fromkeys(("price", "usefulness", "quality", "trust", "novelty", "privacy"), 0.1)
    asked = len(population) if asked is None else asked
    result = {}
    for index, agent in enumerate(population):
        direct = index < asked
        source = agent if direct else population[index % asked]
        result[agent.agent_id] = ConsumerVerdict(
            0.5, dict(beliefs), chance(source), "need", direct=direct,
            donor_id=None if direct else source.agent_id,
        )
    return result


def test_audience_limits_who_is_drawn_and_reports_its_share() -> None:
    audience = Audience(age_min=25, age_max=44, work=("worker",), family=("baby", "child"), places=(1,))
    population = calibrated_population(200, 5, audience)
    assert len(population) == 200
    assert all(25 <= a.age <= 44 and a.context.household.activity == "worker" for a in population)
    assert all(a.context.household.youngest_child_age <= 11 for a in population)
    assert {a.context.memberships.city_tier for a in population} == {1}
    traits, calibration = sources()
    share = audience_share(5, traits.load_catalog(), calibration, audience)
    assert 0.02 < share < 0.30
    assert [a.age for a in calibrated_population(200, 5, audience)] == [a.age for a in population]


def test_no_audience_keeps_the_same_people_and_an_impossible_one_is_refused() -> None:
    assert [a.age for a in calibrated_population(80, 5)] == [a.age for a in calibrated_population(80, 5, Audience())]
    with pytest.raises(AudienceTooNarrow, match="too few"):
        calibrated_population(500, 5, Audience(age_min=60, work=("student",)))


@pytest.mark.parametrize("timing, check", [
    ("steady", lambda early: early == pytest.approx(1 / 3)),
    ("burst", lambda early: early > 0.6),
    ("build", lambda early: early < 0.12),
])
def test_advert_timing_moves_the_same_total(timing, check) -> None:
    launch = LaunchMarket(
        config=MarketConfig(advert_timing=timing), rounds=30, seed=1,
        profile=build_product_semantic_profile(PRODUCT),
    )
    weights = [launch._advert_weight(index) for index in range(1, 31)]
    assert sum(weights) == pytest.approx(30)
    assert check(sum(weights[:10]) / 30)


def test_unhappy_monthly_buyers_cancel_and_one_time_buyers_do_not() -> None:
    population = calibrated_population(150, 5)
    evaluation = ProductEvaluation(source="llm", verdicts=verdicts_for(population, lambda a: 0.6))
    def cancelled(monthly):
        market = MarketConfig(window_days=300, advertising_reach=0.9, monthly=monthly)
        return SimulationEngine().run(PRODUCT, population, CONFIG, evaluation=evaluation, market=market).market
    assert cancelled(False).cancelled_count == 0
    summary = cancelled(True)
    assert 0 < summary.cancelled_count < summary.buyer_count
    assert summary.expected_buyers == pytest.approx(summary.buyer_count, rel=0.25)


def test_borrowed_answers_widen_ranges_instead_of_shrinking_them() -> None:
    population = calibrated_population(400, 5)
    rng = np.random.default_rng(1)
    noise = {a.agent_id: float(rng.beta(1, 8)) for a in population}
    chance = lambda agent: noise[agent.agent_id]
    everyone = ProductEvaluation(verdicts=verdicts_for(population, chance))
    few = ProductEvaluation(verdicts=verdicts_for(population, chance, asked=20))
    assert len(set(answer_groups(population, few))) == 20
    intent = np.asarray([few.verdicts[a.agent_id].buy_probability for a in population])
    outcome = Outcome(intent, np.ones(400), np.zeros(400))
    def width(evaluation):
        found = summarise([outcome], seed=1, groups=answer_groups(population, evaluation)).intent
        return found.high - found.low
    assert width(few) > 2.5 * width(everyone)


def test_only_real_differences_between_groups_are_marked() -> None:
    population = calibrated_population(600, 5)
    rng = np.random.default_rng(2)
    noise = {a.agent_id: float(rng.uniform(0.02, 0.10)) for a in population}
    def parents(agent):
        child = agent.context.household.youngest_child_age
        return noise[agent.agent_id] + (0.3 if child is not None and child <= 2 else 0)
    def marked(chance):
        verdicts = verdicts_for(population, chance)
        for agent in population:
            agent.state.purchase_intent = verdicts[agent.agent_id].buy_probability
        return {s.label: s.difference for s in build_segments(population, verdicts) if s.difference}, verdicts
    found, verdicts = marked(parents)
    assert found["Baby or toddler (0-2)"] == "above" and found["No children"] == "below"
    drivers = explain_differences(population, verdicts)
    assert drivers[0].name == "Family" and 0.3 < drivers[0].share < 1
    assert sum(d.share for d in drivers) <= 1.01
    assert len(marked(lambda agent: noise[agent.agent_id])[0]) <= 2


def test_drivers_need_enough_separate_answers() -> None:
    population = calibrated_population(300, 5)
    assert explain_differences(population, verdicts_for(population, lambda a: a.income_score / 5, asked=48)) == ()


def test_what_if_runs_change_one_thing_and_share_their_luck() -> None:
    population = calibrated_population(200, 5)
    evaluation = ProductEvaluation(
        source="llm", verdicts=verdicts_for(population, lambda a: 0.15),
        price_test=PriceTest((500, 899, 1400), 1, {i: (0.3, 0.15, 0.05) for i in range(20)}),
    )
    config = replace(CONFIG, initiator_rate=0.2)
    scenarios = build_scenarios(config, MarketConfig(), evaluation)
    keys = [scenario.key for scenario in scenarios]
    assert keys[0] == "base" and {"no_talk", "more_adverts", "cheaper", "dearer"} <= set(keys)
    wanted = [s for s in scenarios if s.key in {"base", "no_talk", "cheaper", "dearer"}]
    outcomes = {
        (s.key, i): run_scenario(PRODUCT, population, s, evaluation, i) for s in wanted for i in range(2)
    }
    result = compare([s.key for s in wanted], outcomes, 200, 2)
    change = {s.key: s.change for s in result.scenarios}
    assert change["no_talk"] < 0 < change["cheaper"] and change["dearer"] < 0
    assert outcomes["base", 0] == run_scenario(PRODUCT, population, scenarios[0], evaluation, 0)
