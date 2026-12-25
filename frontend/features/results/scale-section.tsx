"use client";

import { useState } from "react";

import { Field } from "@/components/fields";
import { bigRupees } from "@/lib/launch-format";
import type { AudienceView, OutcomeRange } from "@/types/results";

function big(value: number): string {
  const rounded = value >= 1000 ? Number(value.toPrecision(3)) : Math.round(value);
  return rounded.toLocaleString("en-IN");
}

/** Turns shares into a plan. The market size and the caution are the user's own, and say so. */
export function ScaleSection({
  buyers,
  share,
  price,
  monthly,
  audience,
}: {
  buyers: OutcomeRange | null;
  share: number;
  price: number | null;
  monthly: boolean;
  audience: AudienceView | null;
}) {
  const [reach, setReach] = useState("100000");
  const [trust, setTrust] = useState(50);
  const people = Number(reach.replaceAll(",", ""));
  const valid = Number.isFinite(people) && people >= 0;
  const count = (value: number) => (valid ? people * value * (trust / 100) : 0);
  const low = count(buyers?.low ?? share);
  const middle = count(share);
  const high = count(buyers?.high ?? share);

  return (
    <section className="panel" id="scale" aria-labelledby="scale-title">
      <div className="sectionTop">
        <div>
          <h2 id="scale-title">At your scale</h2>
          <p>
            What these shares would mean for your own market
            {audience && audience.adult_share < 0.995 ? `. The people you chose are about ${Math.max(0.1, audience.adult_share * 100).toFixed(audience.adult_share < 0.1 ? 1 : 0)}% of Indian adults` : ""}.
          </p>
        </div>
      </div>
      <div className="scaleBody">
        <div className="scaleInputs">
          <Field label="People like these you can reach" error={valid ? null : "Use a whole number."}>
            {(ids) => <input {...ids} inputMode="numeric" value={reach} onChange={(event) => setReach(event.target.value)} />}
          </Field>
          <Field
            label={`Count ${trust}% of the simulated buyers`}
            hint="The simulation has not been checked against real sales, so this starts at half. The choice is yours, not a finding."
          >
            {(ids) => (
              <input {...ids} type="range" min={10} max={100} step={5} value={trust} style={{ backgroundSize: `${((trust - 10) / 90) * 100}% 100%` }} onChange={(event) => setTrust(Number(event.target.value))} />
            )}
          </Field>
        </div>
        <dl className="scaleResult">
          <div>
            <dt>Buyers</dt>
            <dd>{big(middle)}</dd>
            {buyers ? <small>likely {big(low)} to {big(high)}</small> : null}
          </div>
          {price ? (
            <div>
              <dt>{monthly ? "Money taken each month" : "Money taken"}</dt>
              <dd>{bigRupees(middle * price)}</dd>
              {buyers ? <small>likely {bigRupees(low * price)} to {bigRupees(high * price)}</small> : null}
            </div>
          ) : null}
        </dl>
      </div>
    </section>
  );
}
