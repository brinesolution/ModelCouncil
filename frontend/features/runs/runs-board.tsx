"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { GrowthChart } from "@/features/charts/growth-chart";
import { RangeLine } from "@/features/charts/range-line";
import { axisTop, rangeText, rupees, sharePercent } from "@/lib/launch-format";
import { compareRuns } from "@/lib/launch-stats";
import { deleteRun, listRuns, type SavedRun } from "@/lib/run-store";

const TONES = ["toneBought", "toneHeard", "toneThird"];

function when(time: number): string {
  return new Date(time).toLocaleString(undefined, { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
}

function facts(run: SavedRun): string {
  return [
    run.price !== null ? rupees(run.price) : null,
    `${run.people.toLocaleString("en-US")} people`,
    `${run.days} days`,
    ...(run.audience ?? []),
  ].filter(Boolean).join(", ");
}

function answeredBy(run: SavedRun): string {
  return run.answeredBy ?? (run.byModel ? "AI model" : "Fixed rules, no AI");
}

function Verdict({ runs }: { runs: SavedRun[] }) {
  const verdict = compareRuns(runs.map((run) => ({ name: run.id, value: run.bought, range: run.boughtRange })));
  if (!verdict) return null;
  const leader = runs.find((run) => run.id === verdict.leader.name)!;
  const sameName = runs.filter((run) => run.product === leader.product).length > 1;
  const name = `${leader.product}${sameName ? ` (seed ${leader.seed})` : ""}`;
  const mixed = new Set(runs.map(answeredBy)).size > 1;
  return (
    <p className="verdict">
      <strong>
        {verdict.clear
          ? `${name} sells clearly better.`
          : `${name} is ahead, but it is too close to call.`}
      </strong>{" "}
      {verdict.clear ? "Its likely range sits above the others." : "The likely ranges overlap, so another run could turn it around."}
      {mixed ? " These runs were answered by different models, which makes them harder to compare." : ""}
    </p>
  );
}

export function RunsBoard() {
  const [runs, setRuns] = useState<SavedRun[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [picked, setPicked] = useState<string[]>([]);
  const [removing, setRemoving] = useState<string | null>(null);

  useEffect(() => {
    listRuns()
      .then((saved) => {
        setRuns(saved);
        setPicked(saved.slice(0, 2).map((run) => run.id));
      })
      .catch(() => setFailed(true));
  }, []);

  function toggle(id: string) {
    setPicked((current) =>
      current.includes(id) ? current.filter((item) => item !== id) : [...current, id].slice(-TONES.length),
    );
  }

  async function remove(id: string) {
    await deleteRun(id);
    setRuns((current) => current?.filter((run) => run.id !== id) ?? null);
    setPicked((current) => current.filter((item) => item !== id));
    setRemoving(null);
  }

  if (failed || runs?.length === 0) {
    return (
      <section className="panel emptyState">
        <h1>{failed ? "This browser will not let the site save runs" : "No runs yet"}</h1>
        <p>
          {failed
            ? "Private windows and strict privacy settings can block it. Results still open right after a run."
            : "Finished runs are kept in this browser, so you can reopen and compare them."}
        </p>
        <Link className="button" href="/simulate">New simulation</Link>
      </section>
    );
  }
  if (!runs) return <div aria-busy="true" />;

  const chosen = runs.filter((run) => picked.includes(run.id));
  const toneOf = (id: string) => TONES[chosen.findIndex((run) => run.id === id)] ?? "";
  const top = axisTop(Math.max(...runs.map((run) => Math.max(run.intent, run.bought, run.intentRange?.[1] ?? 0, run.boughtRange?.[1] ?? 0))));
  const lines = (pick: (run: SavedRun) => number[]) =>
    chosen.map((run) => ({ name: `${run.product}, seed ${run.seed}`, tone: toneOf(run.id), values: pick(run), days: run.days || run.rounds }));

  return (
    <>
      <header className="pageIntro">
        <h1>Runs</h1>
        <p>Your newest 30 runs, kept in this browser. Tick up to three to compare them.</p>
      </header>

      {chosen.length ? (
        <section className="panel" aria-label="Comparison">
          <Verdict runs={chosen} />
          <ul className="legend">
            {chosen.map((run) => (
              <li key={run.id} className={toneOf(run.id)}><i aria-hidden="true" />{run.product}<small>seed {run.seed}</small></li>
            ))}
          </ul>
          <div className="chartPair">
            <GrowthChart title="Heard of it" description="Share of people who know the product exists" series={lines((run) => run.heardLine)} />
            <GrowthChart title="Bought it" description="Share of people who have bought it" series={lines((run) => run.boughtLine)} />
          </div>
        </section>
      ) : null}

      <section className="panel" aria-label="Saved runs">
        <p className="hint">Bought it and would buy share one scale, 0% to {sharePercent(top)}. The band is the likely range.</p>
        <ul className="runRows">
          {runs.map((run) => (
            <li key={run.id} className={toneOf(run.id)}>
              <label className="runPick">
                <input type="checkbox" checked={picked.includes(run.id)} onChange={() => toggle(run.id)} />
                <span className="srOnly">Compare {run.product}, seed {run.seed}</span>
              </label>
              <div className="runName">
                <Link href={`/simulations/result?run=${run.id}`}>{run.product}</Link>
                <small>{facts(run)}</small>
                <small>{answeredBy(run)}, {when(run.savedAt)}, seed {run.seed}</small>
              </div>
              <div className="runMeasure">
                <span>Bought it <strong>{sharePercent(run.bought)}</strong></span>
                <RangeLine value={run.bought} range={run.boughtRange} top={top} />
                <small>{run.boughtRange ? rangeText({ low: run.boughtRange[0], high: run.boughtRange[1] }) : "No range"}</small>
              </div>
              <div className="runMeasure">
                <span>Would buy <strong>{sharePercent(run.intent)}</strong></span>
                <RangeLine value={run.intent} range={run.intentRange} top={top} />
                <small>{run.intentRange ? rangeText({ low: run.intentRange[0], high: run.intentRange[1] }) : "No range"}</small>
              </div>
              <div className="runMeasure runHeard">
                <span>Heard of it <strong>{sharePercent(run.heard)}</strong></span>
              </div>
              <div className="runActions">
                {removing === run.id ? (
                  <>
                    <button type="button" className="dangerButton" onClick={() => remove(run.id)}>Delete for good</button>
                    <button type="button" className="quietButton" onClick={() => setRemoving(null)}>Keep</button>
                  </>
                ) : (
                  <button type="button" className="quietButton" onClick={() => setRemoving(run.id)} aria-label={`Delete ${run.product}, seed ${run.seed}`}>Delete</button>
                )}
              </div>
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}
