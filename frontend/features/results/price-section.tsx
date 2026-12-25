"use client";

import { useState } from "react";

import { Field } from "@/components/fields";
import { bestBy, priceMoney, type PriceMoney } from "@/lib/launch-stats";
import { rupees, sharePercent } from "@/lib/launch-format";
import { readPrice } from "@/lib/run-settings";
import type { PriceCurve } from "@/types/results";

const WIDTH = 480;
const HEIGHT = 240;
const LEFT = 56;
const RIGHT = 22;
const TOP = 18;
const BOTTOM = 34;

function niceTop(value: number): number {
  if (value <= 0) return 1;
  const size = 10 ** Math.floor(Math.log10(value));
  return [1, 1.5, 2, 3, 4, 5, 6, 8, 10].map((step) => step * size).find((step) => step >= value)!;
}

function short(value: number): string {
  const size = Math.abs(value);
  if (size >= 1e7) return `${Number((value / 1e7).toFixed(1))} crore`;
  if (size >= 1e5) return `${Number((value / 1e5).toFixed(1))} lakh`;
  if (size >= 1000) return `${Number((value / 1000).toFixed(1))}k`;
  return String(Number(value.toFixed(size < 10 ? 1 : 0)));
}

function PricePlot({
  title,
  note,
  rows,
  current,
  pick,
  band,
  unit,
  tone,
}: {
  title: string;
  note: string;
  rows: PriceMoney[];
  current: number;
  pick: (row: PriceMoney) => number;
  band?: (row: PriceMoney) => [number, number];
  unit: string;
  tone: string;
}) {
  const [hovered, setHovered] = useState<number | null>(null);
  const prices = rows.map((row) => row.price);
  const first = Math.min(...prices);
  const last = Math.max(...prices);
  const top = niceTop(Math.max(...rows.map((row) => (band ? band(row)[1] : pick(row)))));
  const bottom = Math.min(0, ...rows.map(pick));
  const floor = bottom < 0 ? -niceTop(-bottom) : 0;
  const x = (price: number) => LEFT + 10 + ((price - first) / (last - first || 1)) * (WIDTH - LEFT - RIGHT - 20);
  const y = (value: number) => TOP + (1 - (value - floor) / (top - floor)) * (HEIGHT - TOP - BOTTOM);
  const line = rows.map((row) => `${x(row.price).toFixed(1)},${y(pick(row)).toFixed(1)}`).join(" ");
  const area = band
    ? [...rows.map((row) => `${x(row.price)},${y(band(row)[1])}`), ...[...rows].reverse().map((row) => `${x(row.price)},${y(band(row)[0])}`)].join(" ")
    : null;
  const shown = hovered !== null ? rows[hovered] : null;

  return (
    <figure className={`growthChart ${tone}`}>
      <figcaption><h3>{title}</h3><p>{note}</p></figcaption>
      <div className="growthPlot">
        <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="img" aria-label={`${title}. ${rows.map((row) => `${rupees(row.price)}: ${short(pick(row))}`).join(". ")}`}>
          {[floor, (floor + top) / 2, top].map((value) => (
            <g key={value}>
              <line x1={LEFT} x2={WIDTH - RIGHT} y1={y(value)} y2={y(value)} className="growthGrid" />
              <text x={LEFT - 8} y={y(value) + 4} textAnchor="end" className="growthTick">{short(value)}</text>
            </g>
          ))}
          <line x1={x(current)} x2={x(current)} y1={TOP} y2={HEIGHT - BOTTOM} className="growthCursor" />
          {area ? <polygon points={area} className="growthArea" /> : null}
          <polyline points={line} className="growthLine" />
          {rows.map((row, index) => (
            <g key={row.price}>
              <circle cx={x(row.price)} cy={y(pick(row))} r={hovered === index ? 6 : 4.5} className="growthDot" />
              <text x={x(row.price)} y={HEIGHT - 12} textAnchor="middle" className="growthTick">₹{short(row.price)}</text>
              <rect
                x={x(row.price) - 34}
                y={0}
                width={68}
                height={HEIGHT}
                fill="transparent"
                onPointerEnter={() => setHovered(index)}
                onPointerLeave={() => setHovered(null)}
              />
            </g>
          ))}
        </svg>
        {shown ? (
          <div className="growthTooltip" role="status" style={{ left: `${Math.max(18, Math.min(80, (x(shown.price) / WIDTH) * 100))}%` }}>
            <span>{rupees(shown.price)}{shown.price === current ? ", your price" : ""}</span>
            <strong>{short(pick(shown))} {unit}</strong>
            {band ? <small>likely {short(band(shown)[0])} to {short(band(shown)[1])}</small> : null}
          </div>
        ) : null}
      </div>
    </figure>
  );
}

export function PriceSection({ curve, buyersNow }: { curve: PriceCurve; buyersNow: { low: number; middle: number; high: number } }) {
  const [costText, setCostText] = useState("");
  const typed = readPrice(costText);
  const wrong = Number.isNaN(typed);
  const cost = wrong ? 0 : typed ?? 0;
  const rows = priceMoney(curve.points, buyersNow, cost);
  const current = curve.points.find((point) => point.current)?.price ?? curve.points[0].price;
  const best = bestBy(rows, cost > 0 ? "profit" : "revenue")!;
  const sure = curve.points.find((point) => point.price === best.price)?.best_share ?? 0;
  const edge = best.price === rows[0].price ? "lowest" : best.price === rows[rows.length - 1].price ? "highest" : null;

  return (
    <section className="panel" id="price" aria-labelledby="price-title">
      <div className="sectionTop">
        <div>
          <h2 id="price-title">Price</h2>
          <p>
            {rupees(best.price)} {cost > 0 ? "leaves the most profit" : "brings in the most money"}
            {best.price === current ? ", which is your price now." : `, against ${rupees(current)} now.`}
            {edge ? ` It is the ${edge} price tried, so the best one may lie beyond it.` : ""}
            {cost > 0 ? "" : ` It came out best in ${sharePercent(sure)} of repeated draws.`}
          </p>
        </div>
        <Field label="Cost of one unit in rupees" hint="Adds the profit at each price." error={wrong ? "Use a number." : null}>
          {(ids) => <input {...ids} inputMode="decimal" placeholder="0" value={costText} onChange={(event) => setCostText(event.target.value)} />}
        </Field>
      </div>
      <div className="chartPair">
        <PricePlot
          title="Buyers"
          note="Per 1,000 people, with the likely range"
          rows={rows}
          current={current}
          pick={(row) => row.buyers}
          band={(row) => [row.buyersLow, row.buyersHigh]}
          unit="buyers"
          tone="toneBought"
        />
        <PricePlot
          title={cost > 0 ? "Profit" : "Money taken"}
          note={`Rupees per 1,000 people${cost > 0 ? `, after ${rupees(cost)} a unit` : ""}`}
          rows={rows}
          current={current}
          pick={(row) => (cost > 0 ? row.profit : row.revenue)}
          unit="rupees"
          tone="toneThird"
        />
      </div>
      <p className="hint">
        {curve.people} people answered again at each price. The dashed line marks your price. The slope of the line is surer than its height, because the same people answered at every price.
      </p>
    </section>
  );
}
