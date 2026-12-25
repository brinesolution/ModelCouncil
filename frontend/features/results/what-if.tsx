import { SCENARIOS } from "@/lib/labels";
import { certainty, perThousand, sortedScenarios } from "@/lib/launch-stats";
import type { WhatIf } from "@/types/results";

function buyers(value: number): string {
  const rounded = Math.abs(value) < 10 ? Number(value.toFixed(1)) : Math.round(value);
  return rounded.toLocaleString("en-US");
}

function signed(value: number): string {
  return `${value > 0 ? "+" : value < 0 ? "−" : ""}${buyers(Math.abs(value))}`;
}

/** The same people live through the launch again, with one thing changed at a time. */
export function WhatIfSection({ whatIf }: { whatIf: WhatIf }) {
  const rows = sortedScenarios(whatIf);
  const low = Math.min(0, ...rows.map((row) => row.change_low));
  const high = Math.max(0, ...rows.map((row) => row.change_high));
  const pad = (high - low || 0.01) * 0.04;
  const place = (value: number) => `${((value - low + pad) / (high - low + 2 * pad)) * 100}%`;
  const biggest = [...rows].filter((row) => certainty(row) !== "unclear").sort((a, b) => Math.abs(b.change) - Math.abs(a.change))[0];

  return (
    <section className="panel" id="what-if" aria-labelledby="what-if-title">
      <div className="sectionTop">
        <div>
          <h2 id="what-if-title">What if</h2>
          <p>
            {biggest
              ? `The biggest lever: ${SCENARIOS[biggest.key].charAt(0).toLowerCase()}${SCENARIOS[biggest.key].slice(1)}, ${signed(perThousand(biggest.change))} buyers per 1,000 people.`
              : "None of these changes made a clear difference."}
            {" "}As it stands, {buyers(perThousand(whatIf.base_buyers))} per 1,000 buy.
          </p>
        </div>
      </div>
      <ul className="whatIfRows">
        {rows.map((row) => {
          const sure = certainty(row);
          return (
            <li key={row.key} data-sure={sure}>
              <span className="whatIfName">{SCENARIOS[row.key]}</span>
              <span className="whatIfTrack" aria-hidden="true">
                <i className="whatIfZero" style={{ left: place(0) }} />
                <i className="whatIfRange" style={{ left: place(row.change_low), width: `calc(${place(row.change_high)} - ${place(row.change_low)})` }} />
                <i className="whatIfDot" style={{ left: place(row.change) }} />
              </span>
              <strong>{signed(perThousand(row.change))}</strong>
              <small>
                {sure === "unclear"
                  ? "too close to call"
                  : `${signed(perThousand(row.change_low))} to ${signed(perThousand(row.change_high))}`}
              </small>
            </li>
          );
        })}
      </ul>
      <p className="hint">
        Change in buyers per 1,000 people, with the likely range. The upright line means no change. Based on {whatIf.people.toLocaleString("en-US")} of the people, {whatIf.repeats} times each.
      </p>
    </section>
  );
}
