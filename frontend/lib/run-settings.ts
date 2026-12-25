import type { ModelChoice } from "./model-choice.ts";
import { MAX_SEED } from "./launch-format.ts";
import { DEFAULT_PRODUCT_PRESET_ID, getProductPreset } from "./product-presets.ts";
import {
  advancedValuesFromPreset,
  buildAdvancedConfig,
  effectiveSimulationConfig,
  validateAdvancedSimulationConfig,
  type AdvancedUiValues,
} from "./simulation-config.ts";
import type {
  AdvertTiming,
  AudienceRequest,
  BillingCadence,
  BudgetKey,
  DialogueMode,
  FamilyKey,
  PlaceKey,
  PopulationMode,
  SimulationRequest,
  WordOfMouth,
  WorkKey,
} from "../types/simulation";

export const DRAFT_KEY = "modelcouncil:draft";
export const OLDEST = 100;
export const ROUND_LIMITS: Record<PopulationMode, number> = { small: 100, standard: 50, large: 20 };

/** Everything on the Simulate page except the model, which is remembered on its own. */
export interface RunSettings {
  presetId: string;
  name: string;
  category: string;
  pitch: string;
  price: string;
  billing: BillingCadence;
  population: PopulationMode;
  ageMin: number;
  ageMax: number;
  work: WorkKey[];
  family: FamilyKey[];
  budget: BudgetKey[];
  places: PlaceKey[];
  launchDays: number;
  advertPercent: number;
  advertTiming: AdvertTiming;
  wordOfMouth: WordOfMouth;
  rivalName: string;
  rivalPrice: string;
  priceTest: boolean;
  whatIf: boolean;
  /** Empty means the server decides. */
  respondents: string;
  dialogue: DialogueMode;
  rounds: number;
  /** Empty means a new seed for every run. */
  seed: string;
  fineTuning: boolean;
  advanced: AdvancedUiValues;
}

export const WORK_OPTIONS: readonly { key: WorkKey; label: string }[] = [
  { key: "worker", label: "Working" },
  { key: "homemaker", label: "Homemakers" },
  { key: "student", label: "Students" },
  { key: "seeking_work", label: "Looking for work" },
  { key: "retired", label: "Retired" },
];
export const FAMILY_OPTIONS: readonly { key: FamilyKey; label: string }[] = [
  { key: "baby", label: "Baby or toddler" },
  { key: "child", label: "Child, 3 to 11" },
  { key: "teenager", label: "Teenager" },
  { key: "grown_up", label: "Grown-up children" },
  { key: "none", label: "No children" },
];
export const BUDGET_OPTIONS: readonly { key: BudgetKey; label: string }[] = [
  { key: "low", label: "Lowest third" },
  { key: "middle", label: "Middle third" },
  { key: "high", label: "Highest third" },
];
export const PLACE_OPTIONS: readonly { key: PlaceKey; label: string }[] = [
  { key: 1, label: "Big city" },
  { key: 2, label: "Mid-size city" },
  { key: 3, label: "Small town" },
];

export function productFields(presetId: string): Pick<RunSettings, "presetId" | "name" | "category" | "pitch" | "price" | "billing"> {
  const preset = getProductPreset(presetId) ?? getProductPreset(DEFAULT_PRODUCT_PRESET_ID)!;
  return {
    presetId: preset.id,
    name: preset.name,
    category: preset.category,
    pitch: preset.pitch,
    price: String(preset.price),
    billing: preset.billingCadence,
  };
}

export function defaultSettings(): RunSettings {
  return {
    ...productFields(DEFAULT_PRODUCT_PRESET_ID),
    population: "standard",
    ageMin: 18,
    ageMax: OLDEST,
    work: [],
    family: [],
    budget: [],
    places: [],
    launchDays: 90,
    advertPercent: 45,
    advertTiming: "steady",
    wordOfMouth: "normal",
    rivalName: "",
    rivalPrice: "",
    priceTest: true,
    whatIf: true,
    respondents: "",
    dialogue: "balanced",
    rounds: 20,
    seed: "",
    fineTuning: false,
    advanced: advancedValuesFromPreset("standard"),
  };
}

/** Reads settings kept by an earlier visit. Anything missing or odd falls back to the default. */
export function readDraft(raw: string | null): RunSettings {
  const base = defaultSettings();
  try {
    const saved = JSON.parse(raw ?? "null") as Record<string, unknown> | null;
    if (!saved || typeof saved !== "object") return base;
    const kept: Record<string, unknown> = { ...base };
    for (const [key, value] of Object.entries(base)) {
      const other = saved[key];
      if (typeof other === typeof value && Array.isArray(other) === Array.isArray(value) && other !== null) kept[key] = other;
    }
    kept.advanced = { ...base.advanced, ...(kept.advanced as object) };
    return kept as unknown as RunSettings;
  } catch {
    return base;
  }
}

export function peopleIn(settings: RunSettings): number {
  return effectiveSimulationConfig({
    advancedEnabled: settings.fineTuning,
    populationMode: settings.population,
    advancedValues: settings.advanced,
  }).populationSize;
}

export function audienceOf(settings: RunSettings): AudienceRequest | null {
  const { ageMin, ageMax, work, family, budget, places } = settings;
  const everybody = ageMin === 18 && ageMax === OLDEST && !work.length && !family.length && !budget.length && !places.length;
  return everybody ? null : { age_min: ageMin, age_max: ageMax, work, family, budget, places };
}

/** Price as typed. Null when empty, NaN when it is not a price. */
export function readPrice(text: string): number | null {
  if (text.trim() === "") return null;
  const value = Number(text.replaceAll(",", ""));
  return Number.isFinite(value) && value >= 0 ? value : NaN;
}

export type SettingsProblem = { field: keyof RunSettings; message: string };

/** The first thing that stops a run, in the order the fields appear on the page. */
export function findProblem(settings: RunSettings): SettingsProblem | null {
  const whole = (value: number, low: number, high: number) => Number.isInteger(value) && value >= low && value <= high;
  if (!settings.name.trim()) return { field: "name", message: "Give the product a name." };
  if (settings.pitch.trim().length < 10) return { field: "pitch", message: "Describe the product in at least one sentence." };
  const price = readPrice(settings.price);
  if (Number.isNaN(price)) return { field: "price", message: "The price must be a number in rupees." };
  if (!whole(settings.ageMin, 18, 68)) return { field: "ageMin", message: "The youngest age must be between 18 and 68." };
  if (!whole(settings.ageMax, 18, OLDEST) || settings.ageMax < settings.ageMin) {
    return { field: "ageMax", message: "The oldest age must not be below the youngest." };
  }
  if (!whole(settings.launchDays, 7, 365)) return { field: "launchDays", message: "The launch must last between 7 and 365 days." };
  if (!(settings.advertPercent >= 0 && settings.advertPercent <= 95)) {
    return { field: "advertPercent", message: "Adverts can reach between 0% and 95% of people." };
  }
  const rivalPrice = readPrice(settings.rivalPrice);
  if (Number.isNaN(rivalPrice)) return { field: "rivalPrice", message: "The rival's price must be a number in rupees." };
  if (rivalPrice !== null && !settings.rivalName.trim()) {
    return { field: "rivalName", message: "Name the rival product, or clear its price." };
  }
  if (settings.respondents.trim() && !whole(Number(settings.respondents), 16, 1000)) {
    return { field: "respondents", message: "Ask between 16 and 1,000 people, or leave it empty." };
  }
  if (settings.seed.trim() && !whole(Number(settings.seed), 0, MAX_SEED)) {
    return { field: "seed", message: `The seed must be a whole number up to ${MAX_SEED.toLocaleString("en-US")}.` };
  }
  if (settings.fineTuning) {
    const message = validateAdvancedSimulationConfig(settings.advanced, settings.rounds);
    if (message) return { field: "advanced", message };
  } else if (!whole(settings.rounds, 1, ROUND_LIMITS[settings.population])) {
    return { field: "rounds", message: `Use between 1 and ${ROUND_LIMITS[settings.population]} rounds for this many people.` };
  }
  return null;
}

export function buildRequest(
  settings: RunSettings,
  choice: ModelChoice,
  seed: number,
  runId: string | null,
): SimulationRequest {
  const price = readPrice(settings.price);
  const byModel = choice.source !== "rules";
  return {
    product: {
      name: settings.name.trim(),
      category: settings.category.trim(),
      pitch: settings.pitch,
      price,
      currency: "INR",
      billing_cadence: settings.billing,
    },
    population_mode: settings.population,
    dialogue_mode: byModel ? settings.dialogue : "economy",
    rounds: settings.rounds,
    seed,
    launch_window_days: settings.launchDays,
    advertising_reach: settings.advertPercent / 100,
    advanced_config: settings.fineTuning ? buildAdvancedConfig(settings.advanced) : null,
    model_source: choice.source,
    model_id: choice.modelId,
    respondents: byModel && settings.respondents.trim() ? Number(settings.respondents) : null,
    audience: audienceOf(settings),
    rival: byModel && settings.rivalName.trim()
      ? { name: settings.rivalName.trim(), price: readPrice(settings.rivalPrice) }
      : null,
    advert_timing: settings.advertTiming,
    word_of_mouth: settings.wordOfMouth,
    // Fixed rules never read the pitch or the price closely enough to test either.
    price_test: byModel && settings.priceTest && Boolean(price),
    what_if: settings.whatIf,
    run_id: runId,
  };
}

const STAGE_TEXT: Record<string, string> = {
  people: "Drawing the people",
  reading: "Reading your pitch",
  asking: "Asking people one by one",
  pricing: "Trying other prices",
  simulating: "Playing out the launch",
  writing: "Writing out conversations",
  repeating: "Repeating the launch to find the range",
};

/** The steps this run will go through, in order. */
export function runStages(byModel: boolean, priceTest: boolean): { key: string; label: string }[] {
  return ["people", "reading", "asking", "pricing", "simulating", "writing", "repeating"]
    .filter((key) => byModel || !["reading", "asking", "pricing", "writing"].includes(key))
    .filter((key) => key !== "pricing" || priceTest)
    .map((key) => ({ key, label: STAGE_TEXT[key] }));
}

/** Only what decides who the people are. The product does not matter for that. */
export function peopleRequest(settings: RunSettings, seed: number): SimulationRequest {
  const plain = { ...defaultSettings(), name: "People", category: "", pitch: "Only the people are drawn." };
  return buildRequest(
    {
      ...plain,
      population: settings.population,
      ageMin: settings.ageMin,
      ageMax: settings.ageMax,
      work: settings.work,
      family: settings.family,
      budget: settings.budget,
      places: settings.places,
      fineTuning: settings.fineTuning,
      advanced: settings.advanced,
      rounds: Math.min(settings.rounds, 20) || 1,
    },
    { source: "rules", modelId: null },
    seed,
    null,
  );
}

export function newRunId(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) return crypto.randomUUID();
  return `run-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}
