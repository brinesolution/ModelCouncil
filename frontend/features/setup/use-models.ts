"use client";

import { useCallback, useEffect, useState } from "react";

import { fetchLlmProviders } from "@/lib/api";
import type { LlmProviderCatalog } from "@/types/llm-provider";

/** What can answer right now. Looks again whenever the window comes back into view. */
export function useModels() {
  const [catalog, setCatalog] = useState<LlmProviderCatalog | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [checking, setChecking] = useState(true);

  const load = useCallback(
    () =>
      fetchLlmProviders()
        .then((found) => {
          setCatalog(found);
          setError(null);
        })
        .catch((caught: unknown) => setError(caught instanceof Error ? caught.message : "Could not check the models."))
        .finally(() => setChecking(false)),
    [],
  );

  useEffect(() => {
    void load();
    const onFocus = () => void load();
    window.addEventListener("focus", onFocus);
    return () => window.removeEventListener("focus", onFocus);
  }, [load]);

  const refresh = useCallback(() => {
    setChecking(true);
    void load();
  }, [load]);

  return { catalog, error, checking, refresh };
}
