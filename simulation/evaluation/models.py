from __future__ import annotations

from dataclasses import dataclass, field

from simulation.product.semantic_profile import ProductSemanticProfile

TOPICS: tuple[str, ...] = ("price", "usefulness", "quality", "trust", "novelty", "privacy")
DRIVERS: tuple[str, ...] = ("need", *TOPICS)


@dataclass(frozen=True, slots=True)
class ProductClaim:
    """One specific thing people can repeat about the product."""

    text: str
    topic: str
    valence: float
    strength: float
    stated: bool = True


@dataclass(frozen=True, slots=True)
class AgeLimits:
    """Set only when the product is useless to everybody outside the range."""

    child_from: int | None = None
    child_to: int | None = None
    adult_from: int | None = None
    adult_to: int | None = None


@dataclass(frozen=True, slots=True)
class ProductReading:
    profile: ProductSemanticProfile
    summary: str
    typical_price_inr: float
    billing_cadence: str
    target_groups: tuple[str, ...]
    claims: tuple[ProductClaim, ...]
    age_limits: AgeLimits = AgeLimits()


@dataclass(frozen=True, slots=True)
class ConsumerVerdict:
    """A consumer's first reaction, on the scales the simulation uses."""

    need: float
    beliefs: dict[str, float]
    buy_probability: float
    driver: str
    quote: str = ""
    direct: bool = True
    # The panellist whose answer this is. Set on borrowed answers only.
    donor_id: int | None = None


@dataclass(frozen=True, slots=True)
class PriceTest:
    """The same people's chance of buying at several prices."""

    prices: tuple[float, ...]
    current: int
    answers: dict[int, tuple[float, ...]]


@dataclass(slots=True)
class EvaluationUsage:
    calls: int = 0
    failed_calls: int = 0
    prompt_tokens: int = 0
    cache_hit_tokens: int = 0
    completion_tokens: int = 0

    def add(self, response) -> None:
        self.calls += 1
        self.prompt_tokens += response.usage.prompt_tokens
        self.cache_hit_tokens += response.usage.prompt_cache_hit_tokens
        self.completion_tokens += response.usage.completion_tokens


@dataclass(slots=True)
class ProductEvaluation:
    """Everything the models contributed to one run.

    ``source`` is ``rules`` when no model was used; ``note`` then says why.
    """

    source: str = "rules"
    provider: str | None = None
    model: str | None = None
    reading: ProductReading | None = None
    verdicts: dict[int, ConsumerVerdict] = field(default_factory=dict)
    price_test: PriceTest | None = None
    usage: EvaluationUsage = field(default_factory=EvaluationUsage)
    elapsed_ms: float = 0.0
    from_saved_replies: bool = False
    note: str | None = None

    @property
    def direct_count(self) -> int:
        return sum(verdict.direct for verdict in self.verdicts.values())

    @property
    def estimated_count(self) -> int:
        return len(self.verdicts) - self.direct_count
