"""A stand-in model that answers the two evaluation prompts without a network."""

from __future__ import annotations

import re

from simulation.llm.base import LLMJsonResponse, LLMUsage

SIGNALS = (
    "usefulness_evidence", "quality_evidence", "trust_evidence", "support_reliability",
    "novelty_evidence", "privacy_exposure", "complexity", "recurring_cost", "claim_uncertainty",
    "reliability_risk", "serviceability_risk", "safety_risk", "data_practice_risk",
    "cancellation_friction",
)


def reading_payload(**changes) -> dict:
    data = {name: 0.2 for name in SIGNALS}
    data.update(
        summary="A kettle.",
        billing="one_time",
        typical_price_inr=950,
        target_groups=["people who drink tea"],
        claims=[
            {"text": "the four-minute boil", "topic": "usefulness", "valence": 0.8, "strength": 0.8, "stated": True},
            {"text": "the one-year warranty", "topic": "trust", "valence": 0.6, "strength": 0.6, "stated": True},
            {"text": "the hot outer wall", "topic": "quality", "valence": -0.7, "strength": 0.7, "stated": True},
            {"text": "the unknown brand", "topic": "trust", "valence": -0.5, "strength": 0.5, "stated": False},
        ],
    )
    data.update(changes)
    return data


def panel_row(number: int, *, buy: float, **changes) -> dict:
    row = {
        "i": number, "need": buy, "price": 10, "use": 20, "qual": 5, "trust": 5, "new": 0,
        "priv": 0, "buy": buy, "why": "need", "say": f"Person {number} would think about it.",
    }
    row.update(changes)
    return row


class FakeModel:
    """Parents of young children want the product, everybody else mostly does not."""

    def __init__(self, *, reading: dict | None = None, fail_panel: bool = False) -> None:
        self.reading = reading or reading_payload()
        self.fail_panel = fail_panel
        self.calls = 0
        self.closed = False

    async def generate_json(self, *, system_prompt, user_prompt, **_) -> LLMJsonResponse:
        self.calls += 1
        if "People:\n" not in user_prompt:
            data = self.reading
        elif self.fail_panel:
            raise RuntimeError("secret provider text")
        else:
            rows = []
            for line in user_prompt.split("People:\n", 1)[1].splitlines():
                number = int(line.split(":", 1)[0])
                young = re.search(r"youngest child is [0-9]\b|baby", line)
                rows.append(panel_row(number, buy=(60 if young else 4) + number % 3))
            data = {"r": rows}
        return LLMJsonResponse(
            data=data,
            usage=LLMUsage(prompt_tokens=100, completion_tokens=50, total_tokens=150),
            latency_ms=1.0,
            model="fake",
        )

    async def aclose(self) -> None:
        self.closed = True
