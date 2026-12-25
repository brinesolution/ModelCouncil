"use client";

import { useMemo, useRef, useState } from "react";

import { PopulationCanvas, TOWN } from "@/features/population/population-canvas";
import { waitingCrowd } from "@/lib/demo-population";
import { personName } from "@/lib/launch-replay";
import type { PopulationPreview } from "@/types/results";

/** The people a run will ask, before and while it runs. */
export function CrowdPreview({
  census,
  size,
  waiting,
}: {
  census: PopulationPreview | null;
  size: number;
  waiting: boolean;
}) {
  const [arrangement, setArrangement] = useState(TOWN);
  const safeSize = Number.isInteger(size) ? Math.max(2, Math.min(5000, size)) : 2;
  // Until the real people arrive, plain dots hold their place.
  const people = useMemo(
    () => (census && census.size === safeSize ? waitingCrowd(safeSize, census) : waitingCrowd(safeSize)),
    [census, safeSize],
  );
  const clock = useRef(0);
  const names = [TOWN, ...people.groupings.map((item) => item.name).filter((name) => name !== "Place")];
  const shown = names.includes(arrangement) ? arrangement : TOWN;

  return (
    <div className="crowdPreview">
      <div className="crowdPreviewMap">
        <PopulationCanvas
          people={people}
          clock={clock}
          waiting={waiting}
          arrangement={shown}
          describe={people.groupings.length ? (person) => personName(people, person) : undefined}
          label={`${safeSize} people ${waiting ? "are being asked about the product" : "will hear about the product"}, grouped by ${shown.toLowerCase()}`}
        />
      </div>
      <label className="crowdArrange">
        <span>Group by</span>
        <select value={shown} onChange={(event) => setArrangement(event.target.value)}>
          {names.map((name) => <option key={name}>{name}</option>)}
        </select>
      </label>
    </div>
  );
}
