from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from simulation.product.currency import price_in_inr
from simulation.product.pricing import BillingCadence


class PopulationMode(StrEnum):
    small = "small"
    standard = "standard"
    large = "large"


class ModelSource(StrEnum):
    """Who judges the product and writes the conversations."""

    auto = "auto"
    deepseek = "deepseek"
    ollama = "ollama"
    gemini = "gemini"
    custom = "custom"
    rules = "rules"


class AdvertTiming(StrEnum):
    steady = "steady"
    burst = "burst"
    build = "build"


class WordOfMouth(StrEnum):
    quiet = "quiet"
    normal = "normal"
    lively = "lively"


class DialogueMode(StrEnum):
    economy = "economy"
    balanced = "balanced"
    full = "full"
    full_live = "full_live"


_WEB_ROUND_LIMITS: dict[PopulationMode, int] = {
    PopulationMode.small: 100,
    PopulationMode.standard: 50,
    PopulationMode.large: 20,
}


class ProductPitchInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    category: str = Field(default="General", max_length=120)
    pitch: str = Field(min_length=10, max_length=12000)
    price: float | None = Field(default=None, ge=0)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    billing_cadence: BillingCadence = BillingCadence.auto

    @field_validator("currency")
    @classmethod
    def currency_must_convert(cls, value: str) -> str:
        from backend.app.core.config import get_settings

        price_in_inr(None, value, get_settings().fx_to_inr)
        return value.strip().upper()


class AdvancedSimulationConfig(BaseModel):
    population_size: int = Field(ge=2, le=5_000)
    base_k: int = Field(ge=1, le=128)
    max_conversations_per_round: int = Field(ge=1, le=8)
    initiator_rate: float = Field(ge=0.0, le=1.0)
    weak_tie_rate: float = Field(ge=0.0, le=1.0)
    simulated_minutes_per_round: int = Field(ge=1, le=1_440)


class AudienceInput(BaseModel):
    """Limits who the people are drawn from. An empty list means everybody."""

    age_min: int = Field(default=18, ge=18, le=100)
    age_max: int = Field(default=100, ge=18, le=120)
    work: list[Literal["student", "worker", "homemaker", "seeking_work", "retired"]] = Field(
        default_factory=list
    )
    family: list[Literal["baby", "child", "teenager", "grown_up", "none"]] = Field(
        default_factory=list
    )
    budget: list[Literal["low", "middle", "high"]] = Field(default_factory=list)
    places: list[Literal[1, 2, 3]] = Field(default_factory=list)

    @model_validator(mode="after")
    def ages_must_be_in_order(self) -> "AudienceInput":
        if self.age_min > self.age_max:
            raise ValueError("the youngest age must not be above the oldest age")
        return self


class RivalInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    price: float | None = Field(default=None, ge=0)


class SimulationPreviewRequest(BaseModel):
    product: ProductPitchInput
    population_mode: PopulationMode = PopulationMode.standard
    dialogue_mode: DialogueMode = DialogueMode.balanced
    rounds: int = Field(default=20, ge=1, le=100)
    seed: int = Field(default=42, ge=0, le=2_147_483_647)
    launch_window_days: int = Field(default=90, ge=7, le=365)
    advertising_reach: float = Field(default=0.45, ge=0.0, le=0.95)
    advanced_config: AdvancedSimulationConfig | None = None
    model_source: ModelSource = ModelSource.auto
    model_id: str | None = Field(default=None, max_length=200)
    # People who answer one by one. Everybody else is matched to the closest of them.
    respondents: int | None = Field(default=None, ge=16, le=1000)
    audience: AudienceInput | None = None
    rival: RivalInput | None = None
    advert_timing: AdvertTiming = AdvertTiming.steady
    word_of_mouth: WordOfMouth = WordOfMouth.normal
    price_test: bool = True
    what_if: bool = True
    # Chosen by the client, so that it can follow the run and stop it.
    run_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9-]{8,64}$")

    @model_validator(mode="after")
    def enforce_synchronous_web_budget(self) -> "SimulationPreviewRequest":
        if self.advanced_config is None:
            max_rounds = _WEB_ROUND_LIMITS[self.population_mode]
            if self.rounds > max_rounds:
                raise ValueError(
                    f"{self.population_mode.value} population is limited to "
                    f"{max_rounds} synchronous web rounds"
                )
        elif self.advanced_config.base_k >= self.advanced_config.population_size:
            raise ValueError("advanced base_k must be less than population_size")

        from backend.app.services.simulation_config_service import (
            MAX_SIMULATION_WORKLOAD,
            estimate_conversation_upper_bound,
        )

        upper_bound = estimate_conversation_upper_bound(self)
        if upper_bound > MAX_SIMULATION_WORKLOAD:
            raise ValueError(
                f"simulation workload upper bound {upper_bound} conversations exceeds "
                f"maximum allowed {MAX_SIMULATION_WORKLOAD}"
            )
        return self


class FullLiveSimulationRequest(SimulationPreviewRequest):
    full_live_confirmed: bool = False
    llm_provider: str = Field(min_length=1, max_length=40)
    llm_model: str = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def validate_full_live_confirmation(self) -> "FullLiveSimulationRequest":
        if self.dialogue_mode is not DialogueMode.full_live:
            raise ValueError("Full Live endpoint requires dialogue_mode=full_live")
        if not self.full_live_confirmed:
            raise ValueError("Full Live requires explicit confirmation")
        return self


class FullLiveStartResponse(BaseModel):
    job_id: str
    status: str
    estimated_upper_bound_conversations: int
    llm_provider: str
    llm_model: str


class FullLiveStatusView(BaseModel):
    job_id: str
    status: str
    product_name: str
    population_mode: str
    population_size: int = 0
    rounds: int
    seed: int
    estimated_upper_bound_conversations: int
    llm_provider: str
    llm_model: str
    total_conversations: int | None = None
    processed_conversations: int = 0
    successful_renders: int = 0
    fallback_count: int = 0
    progress_ratio: float = 0.0
    prompt_tokens: int = 0
    prompt_cache_hit_tokens: int = 0
    prompt_cache_miss_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cache_hit_ratio: float = 0.0
    average_latency_ms: float = 0.0
    max_latency_ms: float = 0.0
    estimated_cost_usd: float = 0.0
    provider_model: str | None = None
    error_message: str | None = None
    cancel_requested: bool = False
    # Finer progress while the product is judged and the launch is simulated.
    stage: str | None = None
    stage_done: int = 0
    stage_total: int = 0


class SimulationPresetView(BaseModel):
    population_size: int
    base_k: int
    max_conversations_per_round: int
    initiator_rate: float
    weak_tie_rate: float
    simulated_minutes_per_round: int


class SimulationPreviewResponse(BaseModel):
    status: str
    product_name: str
    billing_cadence: BillingCadence
    advanced_config_enabled: bool
    preset: SimulationPresetView
    rounds: int
    dialogue_mode: DialogueMode
    seed: int
    note: str


class TimelinePointView(BaseModel):
    round: int
    mean_opinion: float
    mean_purchase_intent: float
    positive_share: float
    neutral_share: float
    negative_share: float
    conversation_count: int
    aware_share: float = 1.0
    buyer_share: float = 0.0


class SimulationSummaryView(BaseModel):
    population_size: int
    conversation_count: int
    final_mean_opinion: float
    final_mean_purchase_intent: float
    base_k: int
    final_aware_share: float = 1.0
    final_buyer_share: float = 0.0


class NetworkNodeView(BaseModel):
    id: int
    opinion: float
    purchase_intent: float
    influence: float
    segment: str


class NetworkEdgeView(BaseModel):
    source: int
    target: int
    similarity: float
    weak_tie: bool
    social_layers: list[str]
    primary_layer: str


class NetworkMetricsView(BaseModel):
    node_count: int
    edge_count: int
    mean_degree: float
    median_degree: float
    degree_std: float
    degree_p10: float
    degree_p90: float
    degree_p99: float
    max_degree: int
    degree_gini: float
    target_degree_mean: float
    target_degree_std: float
    connected_components: int
    largest_component_share: float
    clustering_coefficient: float
    weak_tie_share: float
    structured_weak_tie_share: float
    cross_community_edge_share: float
    similarity_mean: float
    similarity_std: float
    similarity_p10: float
    similarity_p90: float
    relationship_mean: float
    relationship_std: float
    directional_trust_mean: float
    directional_trust_std: float
    household_edge_share: float
    workplace_edge_share: float
    local_edge_share: float
    education_edge_share: float
    online_edge_share: float
    affinity_edge_share: float
    multi_layer_edge_share: float
    household_membership_share: float
    workplace_membership_share: float
    education_membership_share: float
    online_membership_share: float


class NetworkView(BaseModel):
    nodes: list[NetworkNodeView]
    edges: list[NetworkEdgeView]
    metrics: NetworkMetricsView


class ConversationTranscriptMessageView(BaseModel):
    speaker_id: int
    text: str


class AgentTraitsView(BaseModel):
    sociability: float
    price_sensitivity: float
    technology_adoption: float
    emotionality: float
    logicality: float
    stubbornness: float
    influence_power: float
    product_need: float
    risk_tolerance: float
    brand_loyalty: float


class SocialMembershipView(BaseModel):
    region_id: str
    city_id: str
    city_tier: int
    locality_id: str
    household_id: str | None = None
    workplace_id: str | None = None
    education_id: str | None = None
    online_interest_ids: list[str]


class AgentProfileView(BaseModel):
    agent_id: int
    age: int
    occupation: str
    income_score: float
    monthly_income_inr: float | None = None
    household_spend_per_person_inr: float | None = None
    youngest_child_age: int | None = None
    primary_language: str
    locale: str
    archetype_key: str
    demographic_key: str
    occupation_key: str
    memberships: SocialMembershipView
    traits: AgentTraitsView


class ConversationView(BaseModel):
    round: int
    conversation_id: str
    agent_a_id: int
    agent_b_id: int
    agent_a_profile: AgentProfileView
    agent_b_profile: AgentProfileView
    topics: list[str]
    transcript: list[ConversationTranscriptMessageView]
    language_source: str
    importance: float
    llm_selected: bool


class DialogueStatsView(BaseModel):
    total_conversations: int
    selected_for_llm: int
    llm_rendered: int
    fallback_count: int
    background_count: int
    provider_available: bool
    provider_model: str | None = None
    prompt_tokens: int = 0
    prompt_cache_hit_tokens: int = 0
    prompt_cache_miss_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cache_hit_ratio: float = 0.0
    average_latency_ms: float = 0.0
    max_latency_ms: float = 0.0
    estimated_cost_usd: float = 0.0


class ReplayAgentStateView(BaseModel):
    id: int
    opinion: float
    purchase_intent: float
    confidence: float
    aware: bool = True
    adopted: bool = False


class ReplayConversationEdgeView(BaseModel):
    conversation_id: str
    source: int
    target: int


class ReplayCheckpointView(BaseModel):
    round: int
    simulated_minutes: int
    nodes: list[ReplayAgentStateView]
    active_conversations: list[ReplayConversationEdgeView]


class PurchaseIntentDistributionView(BaseModel):
    low: int
    medium: int
    high: int


class TopicPressurePointView(BaseModel):
    topic: str
    raw_score: float
    normalized_score: float
    support_score: float
    criticism_score: float
    net_score: float
    normalized_support: float
    normalized_criticism: float


class OpinionDiagnosticsView(BaseModel):
    below_zero_share: float
    strong_negative_share: float
    minimum: float
    median: float
    maximum: float
    strong_negative_threshold: float


class DashboardAnalyticsView(BaseModel):
    purchase_intent_distribution: PurchaseIntentDistributionView
    opinion_diagnostics: OpinionDiagnosticsView
    topic_pressure: list[TopicPressurePointView]


class ClaimView(BaseModel):
    text: str
    topic: str
    valence: float
    stated: bool
    heard_share: float
    times_repeated: int


class EvaluationView(BaseModel):
    """Which model judged the product and how much of the result it supplied."""

    source: str
    provider: str | None = None
    model: str | None = None
    note: str | None = None
    direct_consumers: int = 0
    matched_consumers: int = 0
    calls: int = 0
    failed_calls: int = 0
    elapsed_ms: float = 0.0
    estimated_cost_usd: float = 0.0
    from_saved_replies: bool = False
    product_summary: str | None = None
    price_inr: float | None = None
    typical_price_inr: float | None = None
    target_groups: list[str] = Field(default_factory=list)
    claims: list[ClaimView] = Field(default_factory=list)


class MarketView(BaseModel):
    window_days: int
    aware_from_advertising: int
    aware_from_people: int
    review_count: int
    average_review_stars: float | None = None
    cancelled_count: int = 0
    monthly: bool = False
    advert_timing: AdvertTiming = AdvertTiming.steady


class RangeView(BaseModel):
    low: float
    middle: float
    high: float


class RangesView(BaseModel):
    runs: int
    intent: RangeView
    aware: RangeView
    buyers: RangeView


class SegmentView(BaseModel):
    dimension: str
    label: str
    size: int
    mean_intent: float
    intent_low: float
    intent_high: float
    aware_share: float
    buyer_share: float
    main_reason: str | None = None
    small_sample: bool
    answers: int = 0
    difference: str | None = None


class DriverShareView(BaseModel):
    name: str
    share: float


class PricePointView(BaseModel):
    price: float
    index: float
    index_low: float
    index_high: float
    intent: float
    revenue_per_1000: float
    best_share: float
    current: bool


class PriceCurveView(BaseModel):
    people: int
    points: list[PricePointView]


class ScenarioView(BaseModel):
    key: str
    buyers: float
    aware: float
    change: float
    change_low: float
    change_high: float


class WhatIfView(BaseModel):
    people: int
    repeats: int
    base_buyers: float
    base_aware: float
    scenarios: list[ScenarioView]


class AudienceView(BaseModel):
    """The group a run was limited to, and about how much of all adults it is."""

    description: list[str]
    adult_share: float


class ReasonView(BaseModel):
    driver: str
    leaning: str
    share: float
    mean_intent: float
    quotes: list[str]


class PeopleGroupingView(BaseModel):
    name: str
    labels: list[str]
    codes: list[int]


class PeopleView(BaseModel):
    """Everybody in the run, one list per field, in the same order.

    People are referred to by position. ``heard_from`` is the position of the person
    who told them, or -1 for an advert. Rounds are null when it never happened.
    """

    ids: list[int]
    ages: list[int]
    occupations: list[str]
    occupation_codes: list[int]
    child_ages: list[int | None]
    # Chance of buying before the launch, and at the end of it.
    first_intents: list[float] = Field(default_factory=list)
    intents: list[float]
    # People who answered one by one, and people who bought and then cancelled.
    asked: list[int] = Field(default_factory=list)
    cancelled: list[int] = Field(default_factory=list)
    groupings: list[PeopleGroupingView]
    towns: list[int]
    heard_round: list[int | None]
    heard_from: list[int | None]
    bought_round: list[int | None]
    satisfied: list[bool | None]
    reasons: list[str]
    reason_codes: list[int | None]
    quotes: dict[int, str]
    # One list per round: position pairs of the people who talked, flattened.
    talks: list[list[int]]


class SimulationRunResponse(BaseModel):
    synthetic: bool
    status: str
    product_name: str
    billing_cadence: BillingCadence
    population_mode: PopulationMode
    advanced_config_enabled: bool
    dialogue_mode: DialogueMode
    llm_provider: str | None = None
    llm_model: str | None = None
    rounds: int
    seed: int
    preset: SimulationPresetView
    summary: SimulationSummaryView
    timeline: list[TimelinePointView]
    network: NetworkView
    selected_conversations: list[ConversationView]
    dialogue_stats: DialogueStatsView
    analytics: DashboardAnalyticsView
    replay: list[ReplayCheckpointView]
    trait_source: str
    evaluation: EvaluationView | None = None
    market: MarketView | None = None
    ranges: RangesView | None = None
    segments: list[SegmentView] = Field(default_factory=list)
    reasons: list[ReasonView] = Field(default_factory=list)
    people: PeopleView | None = None
    drivers: list[DriverShareView] = Field(default_factory=list)
    price_curve: PriceCurveView | None = None
    what_if: WhatIfView | None = None
    audience: AudienceView | None = None
    rival: RivalInput | None = None


class PopulationPreviewView(BaseModel):
    """The people a run would ask, before any of them hears about the product."""

    size: int
    adult_share: float
    groupings: list[PeopleGroupingView]
    towns: list[int]
    ages: list[int]
    occupations: list[str]
    occupation_codes: list[int]
    child_ages: list[int | None]


class RunProgressView(BaseModel):
    stage: str
    done: int
    total: int
    elapsed_ms: float
