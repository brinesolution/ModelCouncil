import type { LlmModelDescriptor, LlmProviderCatalog, LlmProviderDescriptor } from "../types/llm-provider";
import type { ModelSource } from "../types/simulation";

export interface ModelChoice {
  source: ModelSource;
  /** Null when no model is used. */
  modelId: string | null;
}

export interface MeasuredRun extends ModelChoice {
  people: number;
  seconds: number;
}

export const MODEL_CHOICE_KEY = "modelcouncil:model";
export const MEASURED_RUNS_KEY = "modelcouncil:run-times";
/** Below this a paid account is likely to stop halfway through a run. */
export const LOW_CREDIT_USD = 0.05;
const KEEP_MEASURED = 24;

export function providerFor(catalog: LlmProviderCatalog, source: ModelSource): LlmProviderDescriptor | undefined {
  return catalog.providers.find((provider) => provider.id === source);
}

export function bestModel(provider: LlmProviderDescriptor): LlmModelDescriptor | undefined {
  return provider.models.find((model) => model.recommended) ?? provider.models[0];
}

export function usable(provider: LlmProviderDescriptor | undefined): provider is LlmProviderDescriptor {
  return Boolean(provider?.available && provider.models.length);
}

export function outOfCredit(provider: LlmProviderDescriptor | undefined): boolean {
  return provider?.credit_usd != null && provider.credit_usd <= 0;
}

/** DeepSeek, then this computer, then a service with its own key, then fixed rules. */
export function firstChoice(catalog: LlmProviderCatalog): ModelChoice {
  for (const source of ["deepseek", "ollama", "gemini", "custom"] as const) {
    const provider = providerFor(catalog, source);
    if (usable(provider) && !(provider.credit_usd != null && provider.credit_usd < LOW_CREDIT_USD)) {
      return { source, modelId: bestModel(provider)!.id };
    }
  }
  return { source: "rules", modelId: null };
}

/** Keeps a remembered choice for as long as it can still be used. */
export function settleChoice(catalog: LlmProviderCatalog, remembered: ModelChoice | null): ModelChoice {
  if (!remembered) return firstChoice(catalog);
  if (remembered.source === "rules") return { source: "rules", modelId: null };
  const provider = providerFor(catalog, remembered.source);
  if (!usable(provider)) return firstChoice(catalog);
  const model = provider.models.find((item) => item.id === remembered.modelId) ?? bestModel(provider)!;
  return { source: remembered.source, modelId: model.id };
}

export function readChoice(raw: string | null): ModelChoice | null {
  try {
    const value = JSON.parse(raw ?? "null") as ModelChoice | null;
    if (!value || !["deepseek", "gemini", "custom", "ollama", "rules"].includes(value.source)) return null;
    return { source: value.source, modelId: typeof value.modelId === "string" ? value.modelId : null };
  } catch {
    return null;
  }
}

export function readMeasured(raw: string | null): MeasuredRun[] {
  try {
    const value = JSON.parse(raw ?? "[]") as MeasuredRun[];
    return Array.isArray(value)
      ? value.filter((item) => item && Number.isFinite(item.people) && Number.isFinite(item.seconds))
      : [];
  } catch {
    return [];
  }
}

function same(run: MeasuredRun, choice: ModelChoice): boolean {
  return run.source === choice.source && run.modelId === choice.modelId;
}

export function addMeasured(runs: MeasuredRun[], next: MeasuredRun): MeasuredRun[] {
  return [next, ...runs.filter((run) => !(same(run, next) && run.people === next.people))].slice(0, KEEP_MEASURED);
}

/** The last run with this model and about this many people, if there was one. */
export function measuredFor(runs: MeasuredRun[], choice: ModelChoice, people: number): MeasuredRun | null {
  return runs.find((run) => same(run, choice) && run.people > people * 0.7 && run.people < people * 1.4) ?? null;
}

export function durationText(seconds: number): string {
  if (seconds < 90) return `${Math.max(1, Math.round(seconds))} s`;
  const minutes = seconds / 60;
  return `${minutes < 10 ? minutes.toFixed(1).replace(/\.0$/, "") : Math.round(minutes)} min`;
}

export function sizeText(model: LlmModelDescriptor): string {
  return [
    model.size_bytes ? `${(model.size_bytes / 1e9).toFixed(1)} GB` : null,
    model.parameter_size,
  ].filter(Boolean).join(", ");
}

/** What the project's own comparison with DeepSeek showed. Other models were not compared. */
const MODEL_NOTES: [prefix: string, note: string][] = [
  ["qwen3:8b", "Closest to DeepSeek"],
  ["qwen3:4b", "Faster, nearly as close"],
  ["granite4", "Fastest, but vague about who would buy"],
];

export function modelNote(modelId: string): string | null {
  return MODEL_NOTES.find(([prefix]) => modelId.startsWith(prefix))?.[1] ?? null;
}

/** The project does not know the prices of services that people add with their own key. */
export const ADDED_COST: Record<string, string> = { gemini: "Free on a free Google key", custom: "Set by your plan with the service" };

const ONLINE_NAMES: Record<string, string> = { deepseek: "DeepSeek", gemini: "Google Gemini", custom: "Another service" };

/** "DeepSeek", "qwen3:8b on this computer", "Fixed rules" */
export function whoAnswered(source: string, provider: string | null, model: string | null): string {
  if (source !== "llm") return "Fixed rules, no AI";
  if (provider === "ollama") return `${model ?? "Ollama"} on this computer`;
  return `${ONLINE_NAMES[provider ?? ""] ?? provider ?? "AI model"}${model ? ` (${model})` : ""}`;
}
