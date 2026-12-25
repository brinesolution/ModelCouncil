import type {
  FullLiveSimulationRequest,
  FullLiveStartResponse,
  FullLiveStatusResponse,
} from "@/types/full-live";
import type { LlmProviderCatalog } from "@/types/llm-provider";
import type { PopulationPreview, SimulationRunResponse } from "@/types/results";
import type { RunProgress, SimulationRequest } from "@/types/simulation";

function normalizeApiBaseUrl(value: string | undefined): string {
  const fallback = "http://127.0.0.1:8011/api/v1";
  const raw = (value ?? fallback).replace(/\/+$/, "");
  return raw.endsWith("/api/v1") ? raw : `${raw}/api/v1`;
}

export const API_BASE_URL = normalizeApiBaseUrl(process.env.NEXT_PUBLIC_API_BASE_URL);

/** What the server answered when it refused, with its status code. */
export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

async function responseError(response: Response): Promise<Error> {
  const raw = await response.text();
  if (raw) {
    try {
      const payload = JSON.parse(raw) as { detail?: unknown };
      if (typeof payload.detail === "string" && payload.detail.trim()) {
        return new ApiError(payload.detail, response.status);
      }
      if (Array.isArray(payload.detail)) {
        const messages = payload.detail
          .map((item: { msg?: unknown }) => (typeof item?.msg === "string" ? item.msg : ""))
          .filter(Boolean);
        if (messages.length) return new ApiError(messages.join(" "), response.status);
      }
    } catch {
      // Fall through to the plain response text.
    }
    return new ApiError(raw, response.status);
  }
  return new ApiError(`The server answered with error ${response.status}.`, response.status);
}

async function send(path: string, options: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, options);
  } catch (caught) {
    if (caught instanceof DOMException && caught.name === "AbortError") throw caught;
    throw new Error("The ModelCouncil server is not answering. Check that it is running.");
  }
  if (!response.ok) throw await responseError(response);
  return response;
}

async function postJson<T>(path: string, payload?: unknown, signal?: AbortSignal): Promise<T> {
  const response = await send(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: payload === undefined ? undefined : JSON.stringify(payload),
    signal,
  });
  return (await response.json()) as T;
}

async function getJson<T>(path: string): Promise<T> {
  return (await (await send(path, { cache: "no-store" })).json()) as T;
}

export function fetchLlmProviders(): Promise<LlmProviderCatalog> {
  return getJson<LlmProviderCatalog>("/llm/providers");
}

/** Asks the server to load a local model now, so that a run does not wait for it. */
export async function warmLocalModel(modelId: string): Promise<void> {
  await send("/llm/warm", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ model_id: modelId }),
  });
}

/** The people a run would ask. The same seed gives the same people. */
export function previewPopulation(
  payload: SimulationRequest,
  signal: AbortSignal,
): Promise<PopulationPreview> {
  return postJson<PopulationPreview>("/simulations/population", payload, signal);
}

export function runSimulation(payload: SimulationRequest): Promise<SimulationRunResponse> {
  return postJson<SimulationRunResponse>("/simulations/run", payload);
}

export function fetchRunProgress(runId: string): Promise<RunProgress> {
  return getJson<RunProgress>(`/simulations/progress/${encodeURIComponent(runId)}`);
}

export async function cancelRun(runId: string): Promise<void> {
  await send(`/simulations/progress/${encodeURIComponent(runId)}/cancel`, { method: "POST" });
}

export function startFullLiveSimulation(
  payload: FullLiveSimulationRequest,
): Promise<FullLiveStartResponse> {
  return postJson<FullLiveStartResponse>("/simulations/full-live", payload);
}

export function getFullLiveStatus(jobId: string): Promise<FullLiveStatusResponse> {
  return getJson<FullLiveStatusResponse>(`/simulations/full-live/${encodeURIComponent(jobId)}`);
}

export function getFullLiveResult(jobId: string): Promise<SimulationRunResponse> {
  return getJson<SimulationRunResponse>(
    `/simulations/full-live/${encodeURIComponent(jobId)}/result`,
  );
}

export function cancelFullLiveSimulation(jobId: string): Promise<FullLiveStatusResponse> {
  return postJson<FullLiveStatusResponse>(
    `/simulations/full-live/${encodeURIComponent(jobId)}/cancel`,
  );
}
