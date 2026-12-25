import type {
  AdvertTiming,
  DialogueMode,
  PopulationMode,
  Rival,
  SimulationPreset,
} from "@/types/simulation";

export interface SimulationTimelinePoint {
  round: number;
  mean_opinion: number;
  mean_purchase_intent: number;
  positive_share: number;
  neutral_share: number;
  negative_share: number;
  conversation_count: number;
  aware_share?: number;
  buyer_share?: number;
}

export interface SimulationNetworkNode {
  id: number;
  opinion: number;
  purchase_intent: number;
  influence: number;
  segment: string;
}

export interface SimulationNetworkEdge {
  source: number;
  target: number;
  similarity: number;
  weak_tie: boolean;
  social_layers: string[];
  primary_layer: string;
}

export interface SimulationConversationMessage {
  speaker_id: number;
  text: string;
}

export interface SimulationAgentTraits {
  sociability: number;
  price_sensitivity: number;
  technology_adoption: number;
  emotionality: number;
  logicality: number;
  stubbornness: number;
  influence_power: number;
  product_need: number;
  risk_tolerance: number;
  brand_loyalty: number;
}

export interface SimulationSocialMemberships {
  region_id: string;
  city_id: string;
  city_tier: number;
  locality_id: string;
  household_id: string | null;
  workplace_id: string | null;
  education_id: string | null;
  online_interest_ids: string[];
}

export interface SimulationAgentProfile {
  agent_id: number;
  age: number;
  occupation: string;
  income_score: number;
  monthly_income_inr?: number | null;
  household_spend_per_person_inr?: number | null;
  youngest_child_age?: number | null;
  primary_language: string;
  locale: string;
  archetype_key: string;
  demographic_key: string;
  occupation_key: string;
  memberships: SimulationSocialMemberships;
  traits: SimulationAgentTraits;
}

export interface SimulationConversation {
  round: number;
  conversation_id: string;
  agent_a_id: number;
  agent_b_id: number;
  agent_a_profile: SimulationAgentProfile;
  agent_b_profile: SimulationAgentProfile;
  topics: string[];
  transcript: SimulationConversationMessage[];
  language_source: string;
  importance: number;
  llm_selected: boolean;
}

export interface DialogueRenderStats {
  total_conversations: number;
  selected_for_llm: number;
  llm_rendered: number;
  fallback_count: number;
  background_count: number;
  provider_available: boolean;
  provider_model: string | null;
  prompt_tokens: number;
  prompt_cache_hit_tokens: number;
  prompt_cache_miss_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  cache_hit_ratio: number;
  average_latency_ms: number;
  max_latency_ms: number;
  estimated_cost_usd: number;
}

export interface SimulationReplayAgentState {
  id: number;
  opinion: number;
  purchase_intent: number;
  confidence: number;
  aware?: boolean;
  adopted?: boolean;
}

export interface SimulationReplayConversation {
  conversation_id: string;
  source: number;
  target: number;
}

export interface SimulationReplayCheckpoint {
  round: number;
  simulated_minutes: number;
  nodes: SimulationReplayAgentState[];
  active_conversations: SimulationReplayConversation[];
}

export interface PurchaseIntentDistribution {
  low: number;
  medium: number;
  high: number;
}

export interface TopicPressurePoint {
  topic: string;
  raw_score: number;
  normalized_score: number;
  support_score?: number;
  criticism_score?: number;
  net_score?: number;
  normalized_support?: number;
  normalized_criticism?: number;
}

export interface OpinionDiagnostics {
  below_zero_share: number;
  strong_negative_share: number;
  minimum: number;
  median: number;
  maximum: number;
  strong_negative_threshold: number;
}

export interface DashboardAnalytics {
  purchase_intent_distribution: PurchaseIntentDistribution;
  opinion_diagnostics: OpinionDiagnostics;
  topic_pressure: TopicPressurePoint[];
}

export interface SimulationNetworkMetrics {
  node_count: number;
  edge_count: number;
  mean_degree: number;
  median_degree: number;
  degree_std: number;
  degree_p10: number;
  degree_p90: number;
  degree_p99: number;
  max_degree: number;
  degree_gini: number;
  target_degree_mean: number;
  target_degree_std: number;
  connected_components: number;
  largest_component_share: number;
  clustering_coefficient: number;
  weak_tie_share: number;
  structured_weak_tie_share: number;
  cross_community_edge_share: number;
  similarity_mean: number;
  similarity_std: number;
  similarity_p10: number;
  similarity_p90: number;
  relationship_mean: number;
  relationship_std: number;
  directional_trust_mean: number;
  directional_trust_std: number;
  household_edge_share: number;
  workplace_edge_share: number;
  local_edge_share: number;
  education_edge_share: number;
  online_edge_share: number;
  affinity_edge_share: number;
  multi_layer_edge_share: number;
  household_membership_share: number;
  workplace_membership_share: number;
  education_membership_share: number;
  online_membership_share: number;
}

export interface ProductClaim {
  text: string;
  topic: string;
  valence: number;
  stated: boolean;
  heard_share: number;
  times_repeated: number;
}

export interface ProductEvaluation {
  /** "llm" when a model judged the product, "rules" when none was available. */
  source: string;
  provider: string | null;
  model: string | null;
  note: string | null;
  direct_consumers: number;
  matched_consumers: number;
  calls: number;
  failed_calls: number;
  elapsed_ms: number;
  estimated_cost_usd: number;
  from_saved_replies: boolean;
  product_summary: string | null;
  price_inr: number | null;
  typical_price_inr: number | null;
  target_groups: string[];
  claims: ProductClaim[];
}

export interface MarketOutcome {
  window_days: number;
  aware_from_advertising: number;
  aware_from_people: number;
  review_count: number;
  average_review_stars: number | null;
  /** Missing in runs saved before these were counted. */
  cancelled_count?: number;
  monthly?: boolean;
  advert_timing?: AdvertTiming;
}

export interface OutcomeRange {
  low: number;
  middle: number;
  high: number;
}

export interface OutcomeRanges {
  runs: number;
  intent: OutcomeRange;
  aware: OutcomeRange;
  buyers: OutcomeRange;
}

export interface ConsumerSegment {
  dimension: string;
  label: string;
  size: number;
  mean_intent: number;
  intent_low: number;
  intent_high: number;
  aware_share: number;
  buyer_share: number;
  main_reason: string | null;
  small_sample: boolean;
  /** Separate answers behind the group, and whether it clearly differs from the rest. */
  answers?: number;
  difference?: "above" | "below" | null;
}

/** Share of the differences between people that a trait explains. */
export interface DriverShare {
  name: string;
  share: number;
}

export interface PricePoint {
  price: number;
  /** Buyers compared with the current price, which is 1. */
  index: number;
  index_low: number;
  index_high: number;
  intent: number;
  revenue_per_1000: number;
  /** How often this price earned the most when the answers were drawn again. */
  best_share: number;
  current: boolean;
}

export interface PriceCurve {
  people: number;
  points: PricePoint[];
}

export type ScenarioKey =
  | "no_talk"
  | "more_talk"
  | "fewer_adverts"
  | "more_adverts"
  | "no_reviews"
  | "cheaper"
  | "dearer";

export interface Scenario {
  key: ScenarioKey;
  buyers: number;
  aware: number;
  change: number;
  change_low: number;
  change_high: number;
}

export interface WhatIf {
  people: number;
  repeats: number;
  base_buyers: number;
  base_aware: number;
  scenarios: Scenario[];
}

export interface AudienceView {
  description: string[];
  /** About how much of all Indian adults the group is. */
  adult_share: number;
}

export interface ReasonGroup {
  driver: string;
  leaning: "for" | "against";
  share: number;
  mean_intent: number;
  quotes: string[];
}

export interface Grouping {
  name: string;
  labels: string[];
  codes: number[];
}

/** Who the people are, before anything happens to them. */
export interface Census {
  ages: number[];
  occupations: string[];
  occupation_codes: number[];
  child_ages: (number | null)[];
  groupings: Grouping[];
  towns: number[];
}

export interface PopulationPreview extends Census {
  size: number;
  adult_share: number;
}

/** Everybody in the run, one list per field. People are referred to by position. */
export interface PeopleData extends Census {
  ids: number[];
  /** Chance of buying at the end, and before the launch. */
  intents: number[];
  first_intents?: number[];
  /** People who answered one by one, and people who bought and then cancelled. */
  asked?: number[];
  cancelled?: number[];
  heard_round: (number | null)[];
  /** Position of the person who told them, or -1 for an advert. */
  heard_from: (number | null)[];
  bought_round: (number | null)[];
  satisfied: (boolean | null)[];
  reasons: string[];
  reason_codes: (number | null)[];
  quotes: Record<string, string>;
  /** One list per round: position pairs of the people who talked, flattened. */
  talks: number[][];
}

export interface SimulationRunResponse {
  synthetic: true;
  status: string;
  product_name: string;
  billing_cadence: "one_time" | "monthly" | "yearly";
  population_mode: PopulationMode;
  advanced_config_enabled: boolean;
  dialogue_mode: DialogueMode;
  llm_provider: string | null;
  llm_model: string | null;
  rounds: number;
  seed: number;
  preset: SimulationPreset;
  summary: {
    population_size: number;
    conversation_count: number;
    final_mean_opinion: number;
    final_mean_purchase_intent: number;
    base_k: number;
    final_aware_share?: number;
    final_buyer_share?: number;
  };
  timeline: SimulationTimelinePoint[];
  network: {
    nodes: SimulationNetworkNode[];
    edges: SimulationNetworkEdge[];
    metrics: SimulationNetworkMetrics;
  };
  selected_conversations: SimulationConversation[];
  dialogue_stats: DialogueRenderStats;
  analytics: DashboardAnalytics;
  replay: SimulationReplayCheckpoint[];
  trait_source: string;
  // Missing in results that a browser tab saved before these existed.
  evaluation?: ProductEvaluation | null;
  market?: MarketOutcome | null;
  ranges?: OutcomeRanges | null;
  segments?: ConsumerSegment[];
  reasons?: ReasonGroup[];
  people?: PeopleData | null;
  drivers?: DriverShare[];
  price_curve?: PriceCurve | null;
  what_if?: WhatIf | null;
  audience?: AudienceView | null;
  rival?: Rival | null;
}
