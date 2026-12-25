"""The local model format, its age checks, affordability and the price test."""

import re

import numpy as np
import pytest

from simulation.analytics.price_curve import build_price_curve, intent_change
from simulation.evaluation.affordability import affordability_factor, limit_by_means
from simulation.evaluation.consumer_panel import (
    corrected_chance,
    local_level,
    outside,
    parse_rows,
    rows_from_lines,
    within_age_limits,
)
from simulation.evaluation.evaluator import PanelSettings, evaluate_product
from simulation.evaluation.models import AgeLimits, ConsumerVerdict, EvaluationUsage, PriceTest
from simulation.evaluation.price_test import _never_rising, _rows_from_text, ladder
from simulation.evaluation.product_reader import (
    LINES_PROMPT,
    USUAL_PRICE_PROMPT,
    parse_reading,
    read_product,
    reading_from_lines,
)
from simulation.llm.base import LLMJsonResponse, LLMUsage
from simulation.population.generator import generate_population
from simulation.product.knowledge import ProductKnowledge
from tests.simulation.calibrated import calibrated_population
from tests.simulation.evaluation_fakes import FakeModel, reading_payload

PRODUCT = ProductKnowledge("BoilPro", "A steel kettle that boils in four minutes.", "Kitchen", 899)
LINE = '{n}: need=60 use=40 qual=5 trust=0 say="It costs a bit, number {n}." buy={buy} why=price'


READING = """Sure, here it is:
summary: a steel kettle that boils in four minutes
useful: 60
**quality**: 20
trust: -10
support: 0
new: 10
privacy_risk: 0
hard_to_use: 5
running_cost: 5
unproven: 20
breakdown_risk: 30
repair_trouble: 10
safety_risk: 5
data_misuse: 0
cancel_trouble: 0
billing: one_time
for: students; small families
child_ages: 0-1
adult_ages: none
claim: the four minute boil | usefulness | 60 | 70 | stated
claim: the steel body | quality | 40 | 50 | stated
claim: the low price | price | 50 | 60 | stated
doubt: no word on the warranty | support | -40 | 60
claim: the hot outside | quality | -50 | 50 | doubt
"""


def verdict(buy: float, *, need: float = 0.5) -> ConsumerVerdict:
    beliefs = dict.fromkeys(("price", "usefulness", "quality", "trust", "novelty", "privacy"), 0.4)
    return ConsumerVerdict(need, beliefs, buy, "need", "I like it.")


class LocalModel(FakeModel):
    """Writes lines like a local model. Price answers fall as the price rises."""

    def __init__(self, **changes) -> None:
        super().__init__(**changes)
        self.prompts: list[str] = []
        self.usual_price = "usual=1000 low=700 high=1500"
        self.reading = READING
        self.say = "It costs a bit, number {n}."

    @property
    def line(self) -> str:
        return LINE.replace("It costs a bit, number {n}.", self.say)

    async def generate_text(self, *, system_prompt, user_prompt, **_) -> LLMJsonResponse:
        self.calls += 1
        self.prompts.append(user_prompt)
        if system_prompt in (LINES_PROMPT, USUAL_PRICE_PROMPT):
            text = self.reading if system_prompt == LINES_PROMPT else self.usual_price
            return LLMJsonResponse(data={"text": text}, usage=LLMUsage(), latency_ms=1, model="fake")
        numbers = [int(n) for n in re.findall(r"^(\d+):", user_prompt, flags=re.M)]
        if "Prices:" in user_prompt:
            text = "\n".join(f"{n}: 40 30 20 10 5" for n in numbers)
        else:
            text = "Here you go:\n" + "\n".join(self.line.format(n=n, buy=n) for n in numbers)
        return LLMJsonResponse(
            data={"text": text}, usage=LLMUsage(completion_tokens=9), latency_ms=1, model="fake"
        )


def test_a_product_reading_in_lines_becomes_the_same_reading() -> None:
    reading = parse_reading(reading_from_lines(READING, 1200), PRODUCT)
    assert reading.typical_price_inr == 1200 and reading.billing_cadence == "one_time"
    assert (reading.age_limits.child_from, reading.age_limits.child_to) == (0, 1)
    assert reading.age_limits.adult_from is None
    assert len(reading.claims) == 5
    doubt = next(claim for claim in reading.claims if "warranty" in claim.text)
    assert doubt.valence < 0 and not doubt.stated and doubt.topic == "trust"


def test_a_reading_survives_the_lines_a_small_model_forgets() -> None:
    short = "\n".join(
        line for line in READING.splitlines()
        if not line.startswith(("breakdown_risk", "repair_trouble", "billing"))
    )
    reading = parse_reading(reading_from_lines(short, 899), PRODUCT)
    assert reading.billing_cadence == "one_time" and reading.profile.reliability_risk == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("reply, expected", [
    ("usual=1,500 low=1200 high=2000", 1500), ("usual: Rs 1500", 1500), ("It depends.", 899),
])
async def test_the_usual_price_is_asked_before_the_model_sees_the_price(reply, expected) -> None:
    model = LocalModel()
    model.usual_price = reply
    reading = await read_product(PRODUCT, model, EvaluationUsage(), local=True)
    assert reading.typical_price_inr == expected
    assert "899" not in model.prompts[0] and "899" in model.prompts[1]


@pytest.mark.parametrize("pitch, said, expected", [
    ("Milk formula from birth to twelve months.", "0-12", (0, 1)),
    ("Milk formula from birth to twelve months.", "0-1", (0, 1)),
    ("Follow-on milk, 6 months to 24 months.", "6-24", (0, 2)),
    ("A puzzle for children of 3 to 12 years.", "3-12", (3, 12)),
])
@pytest.mark.asyncio
async def test_ages_in_months_are_not_taken_for_years(pitch, said, expected) -> None:
    model = LocalModel()
    model.reading = READING.replace("child_ages: 0-1", f"child_ages: {said}")
    product = ProductKnowledge("Sample", pitch, "Baby food", 600)
    limits = (await read_product(product, model, EvaluationUsage(), local=True)).age_limits
    assert (limits.child_from, limits.child_to) == expected


def test_a_hopeful_local_model_is_brought_down_without_changing_the_order() -> None:
    level = local_level("qwen3:8b")
    assert local_level("someone/qwen3:14b") == level != local_level("llama3:8b")
    chances = [corrected_chance(value / 100, level) for value in (0, 5, 20, 40, 80, 100)]
    assert chances == sorted(chances) and chances[0] < 0.01
    assert 0.05 < chances[3] < 0.15 and chances[-1] < 0.8


def test_a_reading_with_too_little_in_it_is_refused() -> None:
    with pytest.raises(ValueError):
        parse_reading(reading_from_lines("summary: a kettle\nuseful: 60", 899), PRODUCT)


def test_lines_are_read_even_with_chatter_and_bad_lines() -> None:
    text = "Sure!\n" + LINE.format(n=1, buy=7) + "\n2: need=high buy=3\n**3**: nothing\n"
    rows = parse_rows({"r": rows_from_lines(text)}, 3)
    assert set(rows) == {1}
    assert rows[1].buy_probability == pytest.approx(0.07)
    assert (rows[1].driver, rows[1].quote) == ("price", "It costs a bit, number 1.")


@pytest.mark.parametrize("text, quote, driver", [
    ("1: need=60 use=40 qual=-50 trust=0 say=No thanks; buy=2 why=newness", "No thanks", "novelty"),
    ("1: need=60 use=40 qual=-50 trust=0 say: \"No, thanks\", buy=2", "No, thanks", "quality"),
    ("1: need=10 use=40 qual=-50 trust=0 buy=2 why=no_money", "", "need"),
])
def test_a_line_may_lose_its_quote_or_reason(text, quote, driver) -> None:
    row = parse_rows({"r": rows_from_lines(text)}, 1)[1]
    assert (row.buy_probability, row.quote, row.driver) == (0.02, quote, driver)


@pytest.mark.parametrize("raw, expected", [
    ({"child_age_from": 0, "child_age_to": 1, "adult_age_from": None, "adult_age_to": None}, (0, 1, None, None)),
    ({"child_age_from": 0, "child_age_to": 17}, (None, None, None, None)),
    ({"adult_age_from": 60, "adult_age_to": 100}, (None, None, 60, 100)),
    ({"adult_age_from": 18, "adult_age_to": 90}, (None, None, None, None)),
    ({"child_age_from": "0", "child_age_to": True}, (None, None, None, None)),
    ("everyone", (None, None, None, None)),
])
def test_age_limits_are_optional_and_checked(raw, expected) -> None:
    limits = parse_reading(reading_payload(age_limits=raw), PRODUCT).age_limits
    assert (limits.child_from, limits.child_to, limits.adult_from, limits.adult_to) == expected


def test_people_outside_the_age_limits_cannot_want_a_baby_product() -> None:
    population = calibrated_population(300, 4)
    limits = AgeLimits(child_from=0, child_to=1)
    result = within_age_limits(
        population, {agent.agent_id: verdict(0.6, need=0.9) for agent in population}, limits
    )
    babies = [a for a in population if a.context.household.youngest_child_age in (0, 1)]
    assert babies and all(result[a.agent_id].buy_probability == 0.6 for a in babies)
    others = [a for a in population if outside(a, limits)]
    assert len(others) == len(population) - len(babies)
    assert all(result[a.agent_id].buy_probability <= 0.03 for a in others)
    assert all(result[a.agent_id].quote == "" for a in others)
    # A population without family information is left alone.
    assert not outside(generate_population(2, 1)[0], limits)


def test_a_price_far_above_household_money_limits_the_chance() -> None:
    assert affordability_factor(899, "one_time", 30_000) == 1.0
    assert affordability_factor(None, "one_time", 30_000) == 1.0
    assert affordability_factor(240_000, "one_time", 30_000) < 0.1
    assert affordability_factor(20_000, "monthly", 30_000) < affordability_factor(20_000, "one_time", 30_000)
    population = calibrated_population(120, 4)
    asked = {agent.agent_id: verdict(0.12) for agent in population}
    watch = limit_by_means(population, asked, price=240_000, billing="one_time")
    assert np.mean([v.buy_probability for v in watch.values()]) < 0.03
    assert limit_by_means(population, asked, price=899, billing="one_time") == asked


def test_price_ladder_is_round_sorted_and_keeps_todays_price() -> None:
    prices, current = ladder(899)
    assert prices[current] == 899 and list(prices) == sorted(prices) and len(prices) == 5
    assert ladder(5)[0][ladder(5)[1]] == 5
    assert _never_rising([0.2, 0.4, 0.1]) == pytest.approx([0.3, 0.3, 0.1])
    assert _rows_from_text("1: 40 30 20\nnonsense\n2: 5, 4, 3") == [(1, [40, 30, 20]), (2, [5, 4, 3])]


def test_price_curve_compares_the_same_people() -> None:
    test = PriceTest((80, 100, 125), 1, {i: (0.4, 0.2 + i / 1000, 0.05) for i in range(40)})
    curve = build_price_curve(test, 0.10, seed=1)
    assert [point.current for point in curve.points] == [False, True, False]
    assert curve.points[1].index == 1 and curve.points[1].intent == pytest.approx(0.10)
    assert curve.points[0].index > 1 > curve.points[2].index
    assert curve.points[0].index_low <= curve.points[0].index <= curve.points[0].index_high
    assert sum(point.best_share for point in curve.points) == pytest.approx(1)
    assert intent_change(test, 0.9) > 1 > intent_change(test, 1.1)
    assert intent_change(test, 3) is None
    assert build_price_curve(None, 0.1, seed=1) is None


@pytest.mark.asyncio
async def test_a_person_who_calls_it_too_expensive_does_not_like_the_price() -> None:
    cheap = ProductKnowledge("BoilPro", "A steel kettle.", "Kitchen", 199)

    async def prices(say: str) -> list[float]:
        model = LocalModel()
        model.say = say
        evaluation = await evaluate_product(
            product=cheap, population=calibrated_population(16, 2), provider=model,
            provider_id="ollama", model_id="fake", seed=1, settings=PanelSettings(16, 8, 1, True, 0),
        )
        return [verdict.beliefs["price"] for verdict in evaluation.verdicts.values()]

    assert min(await prices("Costs little, and I like it")) > 0
    assert max(await prices("It’s too expensive for me")) <= -0.3


@pytest.mark.asyncio
async def test_a_local_run_asks_in_lines_reports_progress_and_repeats_from_disk(tmp_path) -> None:
    population = calibrated_population(60, 2)
    model = LocalModel()
    steps = []

    async def run():
        return await evaluate_product(
            product=PRODUCT, population=population, provider=model, provider_id="ollama",
            model_id="fake", seed=1, settings=PanelSettings(24, 8, 1, True, 16), store=tmp_path,
            report=lambda *step: steps.append(step),
        )

    first = await run()
    assert first.source == "llm" and first.direct_count == 24
    assert first.price_test.answers and first.price_test.prices[first.price_test.current] == 899
    asked = [prompt for prompt in model.prompts if "People:" in prompt and "Prices:" not in prompt]
    assert any("not who this is for" in prompt for prompt in asked)
    assert all("Analyst's scores: use=60 qual=20 trust=-10" in prompt for prompt in asked)
    assert all("the price is" in prompt for prompt in asked)
    # A guessed doubt is not handed out, or everybody repeats it.
    assert not any("the hot outside" in prompt for prompt in asked)
    # Local models trust too easily.
    assert all(v.beliefs["trust"] == pytest.approx(-0.1) for v in first.verdicts.values())
    # The price is worked out from each person's money, not asked.
    prices = {v.beliefs["price"] for v in first.verdicts.values() if v.direct}
    assert len(prices) > 5 and all(-1 <= price <= 1 for price in prices)
    assert ("asking", 24, 24) in steps and [s for s, *_ in steps][-1] == "pricing"
    borrowed = [v for v in first.verdicts.values() if not v.direct]
    assert borrowed and all(first.verdicts[v.donor_id].direct for v in borrowed)

    calls = model.calls
    again = await run()
    assert model.calls == calls and again.from_saved_replies
    assert (again.verdicts, again.price_test, again.reading) == (
        first.verdicts, first.price_test, first.reading
    )
