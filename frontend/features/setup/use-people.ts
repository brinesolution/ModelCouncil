"use client";

import { useEffect, useState } from "react";

import { previewPopulation } from "@/lib/api";
import type { SimulationRequest } from "@/types/simulation";
import type { PopulationPreview } from "@/types/results";

const WAIT_MS = 350;

/** Draws the people a run would ask, shortly after the last change. Null request means "do not draw". */
export function usePeople(request: SimulationRequest | null) {
  const [people, setPeople] = useState<PopulationPreview | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const key = request ? JSON.stringify(request) : "";

  useEffect(() => {
    if (!key) return;
    const stop = new AbortController();
    const timer = setTimeout(() => {
      previewPopulation(JSON.parse(key) as SimulationRequest, stop.signal)
        .then((drawn) => {
          setPeople(drawn);
          setProblem(null);
        })
        .catch((caught: unknown) => {
          if (stop.signal.aborted) return;
          setProblem(caught instanceof Error ? caught.message : "The people could not be drawn.");
        });
    }, WAIT_MS);
    return () => {
      clearTimeout(timer);
      stop.abort();
    };
  }, [key]);

  return { people, problem };
}
