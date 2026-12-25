"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { LaunchExplorer } from "@/features/population/launch-explorer";
import { Conversations } from "@/features/results/conversations";
import { PriceSection } from "@/features/results/price-section";
import { RunDetails } from "@/features/results/run-details";
import { RunHeader } from "@/features/results/run-header";
import { ScaleSection } from "@/features/results/scale-section";
import { SpreadSection } from "@/features/results/spread-section";
import { WhatIfSection } from "@/features/results/what-if";
import { WhoSection } from "@/features/results/who-section";
import { WhySection } from "@/features/results/why-section";
import { loadRun } from "@/lib/run-store";
import type { SimulationRunResponse } from "@/types/results";

type Loaded = { id: string | null; result: SimulationRunResponse | null };

export function ResultView() {
  const id = useSearchParams().get("run");
  const [loaded, setLoaded] = useState<Loaded | null>(null);

  useEffect(() => {
    let current = true;
    loadRun(id)
      .catch(() => null)
      .then((result) => { if (current) setLoaded({ id, result }); });
    return () => { current = false; };
  }, [id]);

  if (!loaded || loaded.id !== id) return <div className="page" aria-busy="true" />;
  const { result } = loaded;
  if (!result?.market || !result.evaluation) return <NoResult old={Boolean(result)} />;
  return <Result key={id} result={result} />;
}

function NoResult({ old }: { old: boolean }) {
  return (
    <div className="page">
      <section className="panel emptyState">
        <h1>{old ? "This run is from an older version" : "This run is not saved here"}</h1>
        <p>
          {old
            ? "Run the simulation again to see it on this page."
            : "Runs are kept in the browser that made them. The newest 30 are listed under Runs."}
        </p>
        <div className="buttonRow">
          <Link className="button" href="/simulate">New simulation</Link>
          <Link className="button buttonPlain" href="/runs">See saved runs</Link>
        </div>
      </section>
    </div>
  );
}

function Result({ result }: { result: SimulationRunResponse }) {
  const [selected, setSelected] = useState<number | null>(null);
  const market = result.market!;
  const evaluation = result.evaluation!;
  const people = result.people ?? null;
  const segments = result.segments ?? [];
  const bought = result.summary.final_buyer_share ?? 0;
  const dayOf = useCallback(
    (round: number) => Math.round((round / Math.max(1, result.rounds)) * market.window_days),
    [result.rounds, market.window_days],
  );
  const showPerson = useCallback((person: number) => {
    setSelected(person);
    document.getElementById("map")?.scrollIntoView({ block: "start" });
  }, []);

  const sections: [string, string, boolean][] = [
    ["map", "The launch", Boolean(people)],
    ["what-if", "What if", Boolean(result.what_if?.scenarios.length)],
    ["price", "Price", Boolean(result.price_curve?.points.length)],
    ["who", "Who", segments.length > 0],
    ["why", "Why", Boolean(result.reasons?.length || evaluation.claims.length)],
    ["spread", "How it spread", Boolean(people)],
    ["talk", "Conversations", true],
    ["scale", "At your scale", true],
    ["details", "Details", true],
  ];

  return (
    <div className="page resultPage">
      <div className="resultTop">
        <nav className="resultNav" aria-label="Sections of this result">
          {sections.filter(([, , shown]) => shown).map(([key, label]) => <a key={key} href={`#${key}`}>{label}</a>)}
        </nav>
        <Link className="button buttonPlain" href="/simulate">Change and run again</Link>
      </div>
      <RunHeader result={result} />
      {people ? <LaunchExplorer result={result} people={people} selected={selected} onSelect={setSelected} /> : null}
      {result.what_if?.scenarios.length ? <WhatIfSection whatIf={result.what_if} /> : null}
      {result.price_curve?.points.length ? (
        <PriceSection curve={result.price_curve} buyersNow={result.ranges?.buyers ?? { low: bought, middle: bought, high: bought }} />
      ) : null}
      <WhoSection segments={segments} drivers={result.drivers ?? []} people={people} />
      <WhySection reasons={result.reasons ?? []} claims={evaluation.claims} />
      {people ? <SpreadSection people={people} rounds={result.rounds} dayOf={dayOf} onShowPerson={showPerson} /> : null}
      <Conversations conversations={result.selected_conversations} dayOf={dayOf} />
      <ScaleSection
        buyers={result.ranges?.buyers ?? null}
        share={bought}
        price={evaluation.price_inr}
        monthly={result.billing_cadence === "monthly"}
        audience={result.audience ?? null}
      />
      <RunDetails result={result} dayOf={dayOf} />
    </div>
  );
}
