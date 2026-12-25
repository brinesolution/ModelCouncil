import type { Metadata } from "next";
import { Suspense } from "react";

import { ResultView } from "@/features/results/result-view";

export const metadata: Metadata = { title: "Results | ModelCouncil" };

export default function SimulationResultPage() {
  return (
    <Suspense fallback={<div className="page" aria-busy="true" />}>
      <ResultView />
    </Suspense>
  );
}
