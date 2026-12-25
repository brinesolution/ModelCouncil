"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { rupees, sharePercent } from "@/lib/launch-format";
import { listRuns, type SavedRun } from "@/lib/run-store";

/** The last few runs on the home page. Shows nothing until there is one. */
export function RecentRuns() {
  const [runs, setRuns] = useState<SavedRun[]>([]);
  useEffect(() => {
    listRuns().then((saved) => setRuns(saved.slice(0, 3))).catch(() => setRuns([]));
  }, []);
  if (!runs.length) return null;

  return (
    <section className="homeBlock" aria-labelledby="recent-title">
      <div className="sectionTop">
        <h2 id="recent-title">Your latest runs</h2>
        <Link className="quietButton" href="/runs">Compare all runs</Link>
      </div>
      <ul className="recentRuns">
        {runs.map((run) => (
          <li key={run.id}>
            <Link href={`/simulations/result?run=${run.id}`}>
              <strong>{run.product}</strong>
              <span>{run.price !== null ? `${rupees(run.price)}, ` : ""}{run.people.toLocaleString("en-US")} people</span>
              <span><b>{sharePercent(run.bought)}</b> bought it</span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
