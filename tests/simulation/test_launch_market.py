import asyncio
from dataclasses import replace
from functools import lru_cache

import pytest

import numpy as np

from simulation.analytics.people import build_people
from simulation.analytics.segments import build_reasons, build_segments
from simulation.analytics.uncertainty import outcome_of, run_replicate, summarise
from simulation.engine import SimulationConfig, SimulationEngine
from simulation.evaluation.evaluator import PanelSettings, evaluate_product
from simulation.market.dynamics import MarketConfig, _choose
from simulation.population.generator import generate_population
from simulation.product.knowledge import ProductKnowledge
from tests.simulation.evaluation_fakes import FakeModel, reading_payload

PRODUCT = ProductKnowledge("BoilPro", "A steel kettle that boils in four minutes.", "Kitchen", 899)
CONFIG = SimulationConfig(rounds=10, seed=3, k=8)


@lru_cache
def population():
    return generate_population(200, 3)


@lru_cache
def evaluation(buy_shift: float = 0.0):
    result = asyncio.run(
        evaluate_product(
            product=PRODUCT, population=population(), provider=FakeModel(reading=reading_payload()),
            provider_id="fake", model_id="fake", seed=3, settings=PanelSettings(200, 16, 8),
        )
    )
    result.verdicts = {
        key: replace(verdict, buy_probability=min(1.0, verdict.buy_probability + buy_shift))
        for key, verdict in result.verdicts.items()
    }
    return result


def launch(market=MarketConfig(), *, buy_shift=0.0):
    return SimulationEngine().run(
        PRODUCT, population(), CONFIG, evaluation=evaluation(buy_shift), market=market
    )


def test_launch_starts_unknown_and_never_shrinks() -> None:
    result = launch()
    aware = [point.aware_share for point in result.timeline]
    bought = [point.buyer_share for point in result.timeline]
    assert aware[0] < 0.1 and bought[0] == 0
    assert aware == sorted(aware) and bought == sorted(bought)
    assert all(agent.state.aware for agent in result.population if agent.state.adopted)
    assert all(b <= a for a, b in zip(aware, bought, strict=True))
    summary = result.market
    assert summary.aware_from_advertising + summary.aware_from_people == summary.aware_count
    # The starting population is an input and must stay untouched.
    assert not any(agent.state.adopted for agent in population())


def test_same_seed_repeats_exactly() -> None:
    first, second = launch(), launch()
    assert first.timeline == second.timeline
    assert [e.result.transcript for e in first.conversations] == [
        e.result.transcript for e in second.conversations
    ]


def test_more_advertising_reaches_more_people() -> None:
    quiet = launch(MarketConfig(advertising_reach=0.0))
    loud = launch(MarketConfig(advertising_reach=0.9))
    assert loud.market.aware_from_advertising > 2 * quiet.market.aware_from_advertising
    assert loud.market.aware_count > quiet.market.aware_count


def test_wanted_products_and_longer_windows_sell_more() -> None:
    normal = launch(buy_shift=0.2).market.buyer_count
    assert normal > launch().market.buyer_count
    assert launch(MarketConfig(window_days=7), buy_shift=0.2).market.buyer_count < normal / 2


def test_people_talk_about_the_actual_product() -> None:
    result = launch()
    texts = " ".join(
        turn["text"] for entry in result.conversations for turn in entry.result.transcript
    )
    for claim in ("the four-minute boil", "the one-year warranty", "the hot outer wall"):
        assert claim in texts
    spread = {item.claim.text: item for item in result.market.claims}
    assert spread["the four-minute boil"].times_repeated > 0
    assert 0 < spread["the four-minute boil"].heard_by <= 200


def test_without_a_market_everybody_knows_the_product() -> None:
    result = SimulationEngine().run(PRODUCT, population(), CONFIG)
    assert result.market is None
    assert {point.aware_share for point in result.timeline} == {1.0}


@pytest.mark.parametrize("field", ["advertising_reach", "review_rate"])
def test_market_settings_are_checked(field) -> None:
    with pytest.raises(ValueError, match=field):
        MarketConfig(**{field: 1.2})


def test_segments_cover_everybody_once_per_dimension() -> None:
    result = launch()
    segments = build_segments(result.population, result.evaluation.verdicts)
    sizes = {}
    for segment in segments:
        sizes[segment.dimension] = sizes.get(segment.dimension, 0) + segment.size
        assert segment.intent_low <= segment.mean_intent <= segment.intent_high
        assert segment.small_sample == (segment.size < 30)
    assert set(sizes.values()) == {200}


def test_reasons_add_up_and_quote_real_answers() -> None:
    result = launch()
    reasons = build_reasons(result.population, result.evaluation.verdicts)
    assert sum(reason.share for reason in reasons) == pytest.approx(1.0)
    said = {verdict.quote for verdict in result.evaluation.verdicts.values()}
    assert all(quote in said for reason in reasons for quote in reason.quotes)
    assert build_reasons(result.population, {}) == []


def test_ranges_hold_the_middle_and_come_from_different_runs() -> None:
    result = launch(buy_shift=0.2)
    others = [
        run_replicate(PRODUCT, population(), CONFIG, evaluation(0.2), MarketConfig(), index)
        for index in range(2)
    ]
    main = outcome_of(result)
    assert not (others[0].bought == main.bought).all()
    assert not (others[0].bought == others[1].bought).all()
    ranges = summarise([main, *others], seed=3)
    assert ranges.runs == 3
    for item in (ranges.intent, ranges.aware, ranges.buyers):
        assert item.low < item.middle < item.high
    assert ranges == summarise([main, *others], seed=3)


def test_people_replay_matches_the_totals() -> None:
    result = launch(buy_shift=0.2)
    people = build_people(result, CONFIG.rounds)
    heard, source, bought = people["heard_round"], people["heard_from"], people["bought_round"]
    for point in result.timeline:
        at = point.round_index
        assert sum(r is not None and r <= at for r in heard) == round(point.aware_share * 200)
        assert sum(r is not None and r <= at for r in bought) == round(point.buyer_share * 200)
    assert source.count(-1) == result.market.aware_from_advertising
    for index, teller in enumerate(source):
        if teller is not None and teller >= 0:
            # Nobody can pass on something they had not heard of yet.
            assert heard[teller] <= heard[index]
            pairs = people["talks"][heard[index] - 1]
            assert {index, teller} in [set(pairs[i : i + 2]) for i in range(0, len(pairs), 2)]
    assert sum(len(pairs) for pairs in people["talks"]) == 2 * len(result.conversations)
    assert all(len(group["codes"]) == 200 for group in people["groupings"])


def test_people_do_not_echo_each_other_while_another_line_is_left():
    options = ("one", "two")
    for seed in range(20):
        said: set[str] = set()
        rng = np.random.default_rng(seed)
        for _ in options:
            said.add(_choose(options, said, rng))
        assert said == set(options)
        assert _choose(options, said, rng) in options
