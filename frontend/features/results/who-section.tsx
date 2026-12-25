"use client";

import { useMemo, useState } from "react";

import { groupInWords } from "@/lib/labels";
import { axisTop, rangeText, sharePercent } from "@/lib/launch-format";
import { SMALL_GROUP, crossTable, strongestCell, type CrossCell } from "@/lib/launch-stats";
import type { ConsumerSegment, DriverShare, PeopleData } from "@/types/results";

const MEASURES = [
  { key: "intent", label: "Would buy" },
  { key: "bought", label: "Bought it" },
  { key: "heard", label: "Heard of it" },
] as const;

function byDimension(segments: ConsumerSegment[]): [string, ConsumerSegment[]][] {
  const groups = new Map<string, ConsumerSegment[]>();
  for (const segment of segments) {
    groups.set(segment.dimension, [...(groups.get(segment.dimension) ?? []), segment]);
  }
  return [...groups];
}

function SegmentBars({ segments }: { segments: ConsumerSegment[] }) {
  const scale = axisTop(Math.max(0, ...segments.map((segment) => segment.intent_high)));
  const at = (value: number) => `${(Math.min(value, scale) / scale) * 100}%`;
  return (
    <>
      <div className="segmentGroups toneBought">
        {byDimension(segments).map(([dimension, members]) => (
          <div key={dimension} className="segmentGroup">
            <h3>{dimension}</h3>
            {members.map((segment) => (
              <div
                key={segment.label}
                className="segmentRow"
                tabIndex={0}
                aria-label={`${segment.label}: ${sharePercent(segment.mean_intent)}, range ${rangeText({ low: segment.intent_low, high: segment.intent_high })}, ${segment.size} people${segment.difference ? `, clearly ${segment.difference} the rest` : ""}`}
              >
                <span className="segmentLabel">
                  {segment.label}
                  <small>
                    {segment.size.toLocaleString("en-US")} people{segment.small_sample ? ", small group" : ""}
                  </small>
                </span>
                <span className="segmentTrack">
                  <i className="segmentBar" style={{ width: at(segment.mean_intent) }} />
                  <i className="segmentRange" style={{ left: at(segment.intent_low), width: `calc(${at(segment.intent_high)} - ${at(segment.intent_low)})` }} />
                </span>
                <strong>
                  {sharePercent(segment.mean_intent)}
                  {segment.difference ? <em data-side={segment.difference}>{segment.difference === "above" ? "▲" : "▼"}</em> : null}
                </strong>
                <span className="segmentTooltip" role="tooltip">
                  Likely {rangeText({ low: segment.intent_low, high: segment.intent_high })}. Bought: {sharePercent(segment.buyer_share)}. Heard of it: {sharePercent(segment.aware_share)}.
                  {segment.main_reason ? ` Most often decided by ${segment.main_reason}.` : ""}
                  {segment.answers !== undefined ? ` Based on ${segment.answers} direct answers.` : ""}
                </span>
              </div>
            ))}
          </div>
        ))}
      </div>
      <p className="hint">
        Average chance of buying, on one scale up to {sharePercent(scale)}. The thin line is the likely range. ▲ and ▼ mark groups that clearly differ from everybody else.
      </p>
    </>
  );
}

function Drivers({ drivers }: { drivers: DriverShare[] }) {
  const shown = drivers.filter((driver) => driver.share >= 0.005).slice(0, 6);
  const explained = Math.min(1, drivers.reduce((sum, driver) => sum + driver.share, 0));
  if (!shown.length) return null;
  const top = Math.max(...shown.map((driver) => driver.share));
  return (
    <div className="subSection">
      <h3>What sets the keen people apart</h3>
      <p>
        The biggest factor is {shown[0].name.toLowerCase()}, behind {sharePercent(shown[0].share)} of the differences between people. {sharePercent(1 - explained)} comes down to the person.
      </p>
      <ul className="driverRows">
        {shown.map((driver) => (
          <li key={driver.name}>
            <span>{driver.name}</span>
            <i aria-hidden="true"><b style={{ width: `${(driver.share / top) * 100}%` }} /></i>
            <strong>{sharePercent(driver.share)}</strong>
          </li>
        ))}
      </ul>
    </div>
  );
}

function HeatGrid({ people }: { people: PeopleData }) {
  const names = people.groupings.map((item) => item.name);
  const [rowName, setRowName] = useState(names.includes("Family") ? "Family" : names[0]);
  const [columnName, setColumnName] = useState(names.includes("Budget") ? "Budget" : names[1]);
  const [measure, setMeasure] = useState<(typeof MEASURES)[number]["key"]>("intent");
  const rows = people.groupings.find((item) => item.name === rowName)!;
  const columns = people.groupings.find((item) => item.name === columnName)!;
  const cells = useMemo(() => crossTable(people, rows, columns), [people, rows, columns]);
  const value = (cell: CrossCell) => cell[measure];
  const top = Math.max(0.0001, ...cells.flat().filter((cell) => cell.size >= SMALL_GROUP).map(value));
  const best = strongestCell(cells);

  return (
    <div className="subSection">
      <div className="heatTop">
        <div>
          <h3>Two traits together</h3>
          {best ? (
            <p>Keenest: {groupInWords(rowName, rows.labels[best.row])} who are also {groupInWords(columnName, columns.labels[best.column])}, {sharePercent(best.cell.intent)}.</p>
          ) : null}
        </div>
        <div className="heatPickers">
          <label><span>Rows</span>
            <select value={rowName} onChange={(event) => setRowName(event.target.value)}>
              {names.map((name) => <option key={name} disabled={name === columnName}>{name}</option>)}
            </select>
          </label>
          <label><span>Columns</span>
            <select value={columnName} onChange={(event) => setColumnName(event.target.value)}>
              {names.map((name) => <option key={name} disabled={name === rowName}>{name}</option>)}
            </select>
          </label>
          <label><span>Show</span>
            <select value={measure} onChange={(event) => setMeasure(event.target.value as typeof measure)}>
              {MEASURES.map((item) => <option key={item.key} value={item.key}>{item.label}</option>)}
            </select>
          </label>
        </div>
      </div>
      <div className="tableScroll">
        <table className={`heatGrid ${measure === "heard" ? "toneHeard" : "toneBought"}`}>
          <thead>
            <tr><td />{columns.labels.map((label) => <th key={label} scope="col">{label}</th>)}</tr>
          </thead>
          <tbody>
            {rows.labels.map((label, row) => (
              <tr key={label}>
                <th scope="row">{label}</th>
                {columns.labels.map((columnLabel, column) => {
                  const cell = cells[row][column];
                  const small = cell.size < SMALL_GROUP;
                  return (
                    <td
                      key={columnLabel}
                      data-small={small || undefined}
                      style={{ "--heat": small ? 0 : Math.min(1, value(cell) / top) } as React.CSSProperties}
                    >
                      {cell.size ? <strong>{sharePercent(value(cell))}</strong> : <span>None</span>}
                      {cell.size ? <small>{cell.size.toLocaleString("en-US")} people</small> : null}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="hint">A stronger colour means a higher share. Groups under {SMALL_GROUP} people are left uncoloured, because one person can swing them.</p>
    </div>
  );
}

export function WhoSection({
  segments,
  drivers,
  people,
}: {
  segments: ConsumerSegment[];
  drivers: DriverShare[];
  people: PeopleData | null;
}) {
  if (!segments.length) return null;
  const above = segments.filter((segment) => segment.difference === "above" && !segment.small_sample)
    .sort((left, right) => right.mean_intent - left.mean_intent);
  return (
    <section className="panel" id="who" aria-labelledby="who-title">
      <div className="sectionTop">
        <div>
          <h2 id="who-title">Who is interested</h2>
          <p>
            {above.length
              ? `Clearly keener than the rest: ${above.slice(0, 3).map((segment) => `${groupInWords(segment.dimension, segment.label)}, ${sharePercent(segment.mean_intent)}`).join("; ")}.`
              : "No group is clearly keener than the rest."}
          </p>
        </div>
      </div>
      <SegmentBars segments={segments} />
      <Drivers drivers={drivers} />
      {people && people.groupings.length > 1 ? <HeatGrid people={people} /> : null}
    </section>
  );
}
