import { whoAnswered } from "@/lib/model-choice";
import type { SimulationRunResponse } from "@/types/results";

/** Finished runs, kept in this browser so they can be reopened and compared. */
export interface SavedRun {
  id: string;
  savedAt: number;
  product: string;
  summary: string | null;
  price: number | null;
  people: number;
  days: number;
  rounds: number;
  seed: number;
  byModel: boolean;
  /** Missing in runs saved before a model could be chosen. */
  answeredBy?: string;
  audience?: string[];
  intent: number;
  intentRange: [number, number] | null;
  heard: number;
  heardRange: [number, number] | null;
  bought: number;
  boughtRange: [number, number] | null;
  heardLine: number[];
  boughtLine: number[];
}

const DATABASE = "modelcouncil";
const LAST_RUN_KEY = "modelcouncil:last-simulation";
const KEEP = 30;

function open(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DATABASE, 1);
    request.onupgradeneeded = () => {
      request.result.createObjectStore("summaries", { keyPath: "id" });
      request.result.createObjectStore("results");
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

function answer<T>(request: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

async function withStores<T>(
  mode: IDBTransactionMode,
  work: (summaries: IDBObjectStore, results: IDBObjectStore) => Promise<T>,
): Promise<T> {
  const database = await open();
  try {
    const transaction = database.transaction(["summaries", "results"], mode);
    const done = new Promise<void>((resolve, reject) => {
      transaction.oncomplete = () => resolve();
      transaction.onabort = () => reject(transaction.error);
    });
    const value = await work(transaction.objectStore("summaries"), transaction.objectStore("results"));
    await done;
    return value;
  } finally {
    database.close();
  }
}

export function summariseRun(result: SimulationRunResponse, id: string, savedAt: number): SavedRun {
  const range = (value?: { low: number; high: number }): [number, number] | null =>
    value ? [value.low, value.high] : null;
  return {
    id,
    savedAt,
    product: result.product_name,
    summary: result.evaluation?.product_summary ?? null,
    price: result.evaluation?.price_inr ?? null,
    people: result.summary.population_size,
    days: result.market?.window_days ?? 0,
    rounds: result.rounds,
    seed: result.seed,
    byModel: result.evaluation?.source === "llm",
    answeredBy: result.evaluation
      ? whoAnswered(result.evaluation.source, result.evaluation.provider, result.evaluation.model)
      : undefined,
    audience: result.audience?.description,
    intent: result.summary.final_mean_purchase_intent,
    intentRange: range(result.ranges?.intent),
    heard: result.summary.final_aware_share ?? 0,
    heardRange: range(result.ranges?.aware),
    bought: result.summary.final_buyer_share ?? 0,
    boughtRange: range(result.ranges?.buyers),
    heardLine: result.timeline.map((point) => point.aware_share ?? 0),
    boughtLine: result.timeline.map((point) => point.buyer_share ?? 0),
  };
}

/** Saves a finished run and returns the address of its results page. */
export async function keepRun(result: SimulationRunResponse): Promise<string> {
  try {
    window.sessionStorage.setItem(LAST_RUN_KEY, JSON.stringify(result));
  } catch {
    // Too large for this tab's storage. The saved copy below still works.
  }
  try {
    const savedAt = Date.now();
    const id = `${savedAt.toString(36)}-${result.seed.toString(36)}`;
    await withStores("readwrite", async (summaries, results) => {
      summaries.put(summariseRun(result, id, savedAt));
      results.put(result, id);
      const ids = (await answer(summaries.getAll()) as SavedRun[])
        .sort((left, right) => right.savedAt - left.savedAt)
        .slice(KEEP)
        .map((run) => run.id);
      for (const old of ids) {
        summaries.delete(old);
        results.delete(old);
      }
    });
    return `/simulations/result?run=${id}`;
  } catch {
    return "/simulations/result";
  }
}

export async function listRuns(): Promise<SavedRun[]> {
  const runs = await withStores("readonly", (summaries) => answer(summaries.getAll()));
  return (runs as SavedRun[]).sort((left, right) => right.savedAt - left.savedAt);
}

export async function loadRun(id: string | null): Promise<SimulationRunResponse | null> {
  if (id) {
    return (await withStores("readonly", (_, results) => answer(results.get(id)))) ?? null;
  }
  const raw = window.sessionStorage.getItem(LAST_RUN_KEY);
  return raw ? (JSON.parse(raw) as SimulationRunResponse) : null;
}

export async function deleteRun(id: string): Promise<void> {
  await withStores("readwrite", async (summaries, results) => {
    summaries.delete(id);
    results.delete(id);
  });
}
