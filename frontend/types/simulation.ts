export type PopulationMode = "small" | "standard" | "large";
export type DialogueMode = "economy" | "balanced" | "full" | "full_live";
export type BillingCadence = "auto" | "one_time" | "monthly" | "yearly";
export type ModelSource = "deepseek" | "gemini" | "custom" | "ollama" | "rules";
export type AdvertTiming = "steady" | "burst" | "build";
export type WordOfMouth = "quiet" | "normal" | "lively";

export type WorkKey = "worker" | "homemaker" | "student" | "seeking_work" | "retired";
export type FamilyKey = "baby" | "child" | "teenager" | "grown_up" | "none";
export type BudgetKey = "low" | "middle" | "high";
export type PlaceKey = 1 | 2 | 3;

export const WEB_ROUND_LIMITS: Record<PopulationMode, number> = {
  small: 100,
  standard: 50,
  large: 20,
};

export interface AdvancedSimulationConfig {
  population_size: number;
  base_k: number;
  max_conversations_per_round: number;
  initiator_rate: number;
  weak_tie_rate: number;
  simulated_minutes_per_round: number;
}

/** Empty lists mean everybody. An oldest age of 100 means no upper limit. */
export interface AudienceRequest {
  age_min: number;
  age_max: number;
  work: WorkKey[];
  family: FamilyKey[];
  budget: BudgetKey[];
  places: PlaceKey[];
}

export interface Rival {
  name: string;
  price: number | null;
}

export interface SimulationRequest {
  product: {
    name: string;
    category: string;
    pitch: string;
    price: number | null;
    currency: string;
    billing_cadence: BillingCadence;
  };
  population_mode: PopulationMode;
  dialogue_mode: DialogueMode;
  rounds: number;
  seed: number;
  launch_window_days: number;
  advertising_reach: number;
  advanced_config: AdvancedSimulationConfig | null;
  model_source: ModelSource;
  model_id: string | null;
  respondents: number | null;
  audience: AudienceRequest | null;
  rival: Rival | null;
  advert_timing: AdvertTiming;
  word_of_mouth: WordOfMouth;
  price_test: boolean;
  what_if: boolean;
  run_id: string | null;
}

export interface SimulationPreset {
  population_size: number;
  base_k: number;
  max_conversations_per_round: number;
  initiator_rate: number;
  weak_tie_rate: number;
  simulated_minutes_per_round: number;
}

export type RunStage =
  | "people"
  | "reading"
  | "asking"
  | "pricing"
  | "simulating"
  | "writing"
  | "repeating";

export interface RunProgress {
  stage: RunStage;
  done: number;
  total: number;
  elapsed_ms: number;
}
