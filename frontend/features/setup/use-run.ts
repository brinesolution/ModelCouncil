"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError, cancelRun, fetchRunProgress, runSimulation } from "@/lib/api";
import { MEASURED_RUNS_KEY, addMeasured, readMeasured } from "@/lib/model-choice";
import { newRunId } from "@/lib/run-settings";
import { keepRun } from "@/lib/run-store";
import type { RunProgress, SimulationRequest } from "@/types/simulation";

const POLL_MS = 500;
const STOPPED = 499;

export type RunState =
  | { phase: "idle"; message: string | null; stopped: boolean }
  | { phase: "running" | "stopping"; progress: RunProgress | null };

function rememberTime(request: SimulationRequest, people: number, seconds: number) {
  try {
    const runs = readMeasured(window.localStorage.getItem(MEASURED_RUNS_KEY));
    const next = addMeasured(runs, { source: request.model_source, modelId: request.model_id, people, seconds });
    window.localStorage.setItem(MEASURED_RUNS_KEY, JSON.stringify(next));
  } catch {
    // Only the "last time" note is lost.
  }
}

/** Starts a run, follows it on the server and opens its results. */
export function useRun() {
  const router = useRouter();
  const [state, setState] = useState<RunState>({ phase: "idle", message: null, stopped: false });
  const runId = useRef<string | null>(null);
  const here = useRef(true);

  useEffect(() => {
    here.current = true;
    return () => { here.current = false; };
  }, []);

  const running = state.phase !== "idle";
  useEffect(() => {
    if (!running) return;
    const timer = setInterval(() => {
      if (!runId.current) return;
      fetchRunProgress(runId.current)
        .then((progress) => setState((now) => (now.phase === "idle" ? now : { ...now, progress })))
        .catch(() => { /* The run has just started or just ended. */ });
    }, POLL_MS);
    return () => clearInterval(timer);
  }, [running]);

  const start = useCallback(async (request: Omit<SimulationRequest, "run_id">) => {
    const id = newRunId();
    runId.current = id;
    setState({ phase: "running", progress: null });
    const started = performance.now();
    try {
      const result = await runSimulation({ ...request, run_id: id });
      if (!result.evaluation?.from_saved_replies) {
        rememberTime(request as SimulationRequest, result.summary.population_size, (performance.now() - started) / 1000);
      }
      // Kept even if the user has gone to another page, so the run shows up under Runs.
      const page = await keepRun(result);
      if (!here.current) return;
      window.scrollTo({ top: 0, behavior: "instant" });
      router.push(page);
    } catch (caught) {
      const stopped = caught instanceof ApiError && caught.status === STOPPED;
      if (here.current) {
        setState({
          phase: "idle",
          stopped,
          message: stopped ? "Stopped. Nothing was saved." : caught instanceof Error ? caught.message : "The run failed.",
        });
      }
    } finally {
      runId.current = null;
    }
  }, [router]);

  const stop = useCallback(() => {
    if (!runId.current) return;
    setState((now) => (now.phase === "idle" ? now : { ...now, phase: "stopping" }));
    cancelRun(runId.current).catch(() => { /* It has already ended. */ });
  }, []);

  const clear = useCallback(() => {
    setState((now) => (now.phase === "idle" && now.message ? { phase: "idle", message: null, stopped: false } : now));
  }, []);

  const fail = useCallback((message: string) => setState({ phase: "idle", message, stopped: false }), []);

  return { state, start, stop, clear, fail };
}
