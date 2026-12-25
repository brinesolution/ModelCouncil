"use client";

import { useEffect, useState } from "react";

export interface StageView {
  key: string;
  label: string;
}

/** The steps of a run. The current one shows how far it has got when that is known. */
export function StageList({
  stages,
  current,
  done,
  total,
}: {
  stages: StageView[];
  current: string | null;
  done: number;
  total: number;
}) {
  const at = stages.findIndex((stage) => stage.key === current);
  const share = total > 1 ? Math.min(1, done / total) : null;
  return (
    <ol className="stageSteps">
      {stages.map((stage, index) => {
        const state = index < at ? "done" : index === at ? "now" : "next";
        return (
          <li key={stage.key} data-state={state} aria-current={state === "now" ? "step" : undefined}>
            <i aria-hidden="true" />
            <span>
              {stage.label}
              {state === "now" && share !== null ? <small>{done.toLocaleString("en-US")} of {total.toLocaleString("en-US")}</small> : null}
              {state === "done" ? <span className="srOnly">, done</span> : null}
            </span>
            {state === "now" ? (
              <b aria-hidden="true" data-moving={share === null || undefined}>
                <em style={{ width: share === null ? undefined : `${share * 100}%` }} />
              </b>
            ) : null}
          </li>
        );
      })}
    </ol>
  );
}

export function RunClock() {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const started = Date.now();
    const timer = setInterval(() => setSeconds(Math.floor((Date.now() - started) / 1000)), 500);
    return () => clearInterval(timer);
  }, []);
  const minutes = Math.floor(seconds / 60);
  return <span className="runClock" role="timer" aria-live="off">{minutes ? `${minutes} min ${seconds % 60} s` : `${seconds} s`}</span>;
}
