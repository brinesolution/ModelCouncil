import json

import pytest

from simulation.evaluation.consumer_panel import match_remaining, parse_rows
from simulation.evaluation.evaluator import PanelSettings, evaluate_product
from simulation.evaluation.product_reader import parse_reading
from simulation.population.generator import generate_population
from simulation.product.knowledge import ProductKnowledge
from simulation.product.pricing import BillingCadence
from tests.simulation.evaluation_fakes import FakeModel, panel_row, reading_payload

PRODUCT = ProductKnowledge("BoilPro", "A steel kettle that boils in four minutes.", "Kitchen", 899)
SETTINGS = PanelSettings(panel_size=24, batch_size=8, concurrency=4)


async def evaluate(model, population, store=None, *, seed=1, product=PRODUCT):
    return await evaluate_product(
        product=product, population=population, provider=model, provider_id="fake",
        model_id="fake", seed=seed, settings=SETTINGS, store=store,
    )


def test_reading_clamps_numbers_and_cleans_claims() -> None:
    claims = [
        {"text": "Two-year warranty.", "topic": "trust", "valence": 3, "strength": 0.5},
        {"text": "USB-C charging", "topic": "usefulness", "valence": 0.4, "strength": 0.5},
        {"text": "the smell", "topic": "smell", "valence": -1, "strength": 1},
        {"text": "the two-year warranty", "topic": "trust", "valence": 1, "strength": 1},
        "not an object",
    ]
    reading = parse_reading(reading_payload(quality_evidence=9, claims=claims), PRODUCT)
    assert reading.profile.quality_evidence == 1.0
    assert reading.profile.reference_price_inr == reading.typical_price_inr == 950
    assert [claim.text for claim in reading.claims] == ["the two-year warranty", "the USB-C charging"]
    assert reading.claims[0].valence == 1.0


@pytest.mark.parametrize("bad", [None, "0.4", True, float("nan")])
def test_reading_rejects_missing_or_unusable_numbers(bad) -> None:
    with pytest.raises(ValueError, match="quality_evidence"):
        parse_reading(reading_payload(quality_evidence=bad), PRODUCT)


def test_seller_choice_of_billing_wins_over_the_model() -> None:
    product = ProductKnowledge("App", "A budgeting app.", "App", 99, billing_cadence=BillingCadence.monthly)
    assert parse_reading(reading_payload(billing="yearly"), product).billing_cadence == "monthly"


def test_panel_rows_are_converted_and_bad_rows_dropped() -> None:
    rows = [
        panel_row(1, buy=250, price=-400, why="Price"),
        panel_row(2, buy=10, say="..."),
        panel_row(2, buy=90),
        panel_row(9, buy=5),
        {"i": 3, "buy": 4},
        "text",
    ]
    verdicts = parse_rows({"r": rows}, 3)
    assert set(verdicts) == {1, 2}
    assert verdicts[1].buy_probability == 1.0
    assert verdicts[1].beliefs["price"] == -1.0
    assert verdicts[1].driver == "price"
    assert verdicts[2].buy_probability == pytest.approx(0.10)
    assert verdicts[2].quote == ""
    assert parse_rows({"r": None}, 3) == {}


def test_panel_rejects_one_filler_answer_for_everybody() -> None:
    assert parse_rows({"r": [panel_row(i, buy=0) for i in range(1, 6)]}, 5) == {}
    assert len(parse_rows({"r": [panel_row(i, buy=i) for i in range(1, 6)]}, 5)) == 5


def test_unasked_people_borrow_an_answer_but_not_a_quote() -> None:
    population = generate_population(40, 2)
    answers = parse_rows({"r": [panel_row(i, buy=i) for i in range(1, 21)]}, 20)
    direct = {agent.agent_id: answers[i] for i, agent in enumerate(population[:20], 1)}
    matched = match_remaining(population, direct, seed=5)
    assert set(matched) == {agent.agent_id for agent in population}
    borrowed = [matched[agent.agent_id] for agent in population[20:]]
    assert all(not verdict.direct and verdict.quote == "" for verdict in borrowed)
    assert {v.buy_probability for v in borrowed} <= {v.buy_probability for v in direct.values()}
    assert matched == match_remaining(population, direct, seed=5)


@pytest.mark.asyncio
async def test_same_seed_reuses_saved_replies_and_a_new_seed_asks_again(tmp_path) -> None:
    population = generate_population(40, 2)
    model = FakeModel()
    first = await evaluate(model, population, tmp_path)
    calls = model.calls
    assert first.source == "llm" and not first.from_saved_replies
    assert (first.direct_count, first.estimated_count) == (24, 16)

    again = await evaluate(model, population, tmp_path)
    assert model.calls == calls and again.from_saved_replies
    assert again.verdicts == first.verdicts and again.reading == first.reading

    await evaluate(model, population, tmp_path, seed=2)
    assert model.calls > calls
    calls = model.calls
    other = ProductKnowledge("BoilPro", "A plastic kettle that leaks.", "Kitchen", 899)
    await evaluate(model, population, tmp_path, product=other)
    assert model.calls > calls


@pytest.mark.asyncio
async def test_a_damaged_saved_file_is_ignored(tmp_path) -> None:
    population = generate_population(24, 2)
    await evaluate(FakeModel(), population, tmp_path)
    saved = next(tmp_path.glob("*.json"))
    saved.write_text(json.dumps({"reading": {}}), encoding="utf-8")
    result = await evaluate(FakeModel(), population, tmp_path)
    assert result.source == "llm" and not result.from_saved_replies


@pytest.mark.asyncio
async def test_failure_falls_back_to_rules_without_leaking_provider_text(tmp_path) -> None:
    result = await evaluate(FakeModel(fail_panel=True), generate_population(24, 2), tmp_path)
    assert result.source == "rules" and result.verdicts == {} and result.reading is None
    assert "only 0 of 24" in result.note and "secret" not in result.note
    assert list(tmp_path.iterdir()) == []
