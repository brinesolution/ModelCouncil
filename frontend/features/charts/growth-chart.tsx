"use client";

import { useState, type KeyboardEvent, type PointerEvent } from "react";

import { axisTop, sharePercent } from "@/lib/launch-format";

export interface GrowthSeries {
  name: string;
  /** CSS class that sets the --series colour. */
  tone: string;
  values: number[];
  days: number;
}

interface GrowthChartProps {
  title: string;
  description: string;
  series: GrowthSeries[];
  /** Day shown by a replay elsewhere on the page. */
  playDay?: number;
}

const WIDTH = 480;
const HEIGHT = 210;
const LEFT = 50;
const RIGHT = 60;
const TOP = 16;
const BOTTOM = 32;
const LABEL_HEIGHT = 20;

function valueAt(item: GrowthSeries, day: number): number {
  const rounds = item.values.length - 1;
  return item.values[Math.max(0, Math.min(rounds, Math.floor((day / item.days) * rounds + 1e-6)))];
}

/** One measure over the launch window, for one run or for several. */
export function GrowthChart({ title, description, series, playDay }: GrowthChartProps) {
  const [hoverDay, setHoverDay] = useState<number | null>(null);
  const top = axisTop(Math.max(0, ...series.flatMap((item) => item.values)));
  const lastDay = Math.max(1, ...series.map((item) => item.days));
  const x = (day: number) => LEFT + (day / lastDay) * (WIDTH - LEFT - RIGHT);
  const y = (value: number) => TOP + (1 - value / top) * (HEIGHT - TOP - BOTTOM);
  const cursor = hoverDay ?? (playDay !== undefined && playDay < lastDay ? playDay : null);
  const single = series.length === 1;

  const paths = series.map((item) =>
    item.values
      .map((value, index) => `${x((index / Math.max(1, item.values.length - 1)) * item.days).toFixed(1)},${y(value).toFixed(1)}`)
      .join(" "),
  );
  const ends = series.map((item) => y(item.values[item.values.length - 1]));
  // Push end labels apart from the bottom up, so every line keeps its number.
  const labelY = [...ends];
  const bottomUp = ends.map((_, index) => index).sort((a, b) => ends[b] - ends[a]);
  bottomUp.forEach((item, order) => {
    if (order) labelY[item] = Math.min(ends[item], labelY[bottomUp[order - 1]] - LABEL_HEIGHT);
  });

  function onMove(event: PointerEvent<SVGSVGElement>) {
    const box = event.currentTarget.getBoundingClientRect();
    const position = ((event.clientX - box.left) / box.width) * WIDTH;
    const day = ((position - LEFT) / (WIDTH - LEFT - RIGHT)) * lastDay;
    setHoverDay(Math.max(0, Math.min(lastDay, Math.round(day))));
  }

  function onKey(event: KeyboardEvent<SVGSVGElement>) {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    const step = Math.max(1, Math.round(lastDay / 20)) * (event.key === "ArrowLeft" ? -1 : 1);
    setHoverDay((current) => Math.max(0, Math.min(lastDay, (current ?? lastDay) + step)));
  }

  return (
    <figure className="growthChart">
      <figcaption>
        <h4>{title}</h4>
        <p>{description}</p>
      </figcaption>
      <div className="growthPlot">
        <svg
          viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
          role="img"
          tabIndex={0}
          aria-label={`${title}. ${series.map((item) => `${item.name}: ${sharePercent(item.values[item.values.length - 1])} by day ${item.days}`).join(". ")}`}
          onPointerMove={onMove}
          onPointerLeave={() => setHoverDay(null)}
          onKeyDown={onKey}
          onBlur={() => setHoverDay(null)}
        >
          {[0, 0.5, 1].map((fraction) => (
            <g key={fraction}>
              <line x1={LEFT} x2={WIDTH - RIGHT} y1={y(fraction * top)} y2={y(fraction * top)} className="growthGrid" />
              <text x={LEFT - 8} y={y(fraction * top) + 4} textAnchor="end" className="growthTick">
                {`${Number((fraction * top * 100).toFixed(1))}%`}
              </text>
            </g>
          ))}
          <text x={LEFT} y={HEIGHT - 8} className="growthTick">Launch</text>
          <text x={WIDTH - RIGHT} y={HEIGHT - 8} textAnchor="end" className="growthTick">Day {lastDay}</text>
          {cursor !== null ? (
            <line x1={x(cursor)} x2={x(cursor)} y1={TOP} y2={HEIGHT - BOTTOM} className="growthCursor" />
          ) : null}
          {series.map((item, index) => (
            <g key={`${item.name}-${index}`} className={item.tone}>
              {single ? (
                <polygon points={`${x(0)},${y(0)} ${paths[index]} ${x(item.days)},${y(0)}`} className="growthArea" />
              ) : null}
              <polyline points={paths[index]} className="growthLine" />
              <circle cx={x(item.days)} cy={ends[index]} r="4.5" className="growthDot" />
              <text x={x(item.days) + 9} y={labelY[index] + 4} className="growthEnd">
                {sharePercent(item.values[item.values.length - 1])}
              </text>
              {cursor !== null && cursor <= item.days ? (
                <circle cx={x(cursor)} cy={y(valueAt(item, cursor))} r="4.5" className="growthDot" pointerEvents="none" />
              ) : null}
            </g>
          ))}
        </svg>
        {hoverDay !== null ? (
          <div
            className="growthTooltip"
            style={{ left: `${Math.max(18, Math.min(80, (x(hoverDay) / WIDTH) * 100))}%` }}
            role="status"
          >
            <span>{hoverDay === 0 ? "Launch" : `Day ${hoverDay}`}</span>
            {series.map((item, index) => (
              <strong key={`${item.name}-${index}`} className={item.tone}>
                {single ? null : <i aria-hidden="true" />}
                {sharePercent(valueAt(item, hoverDay))}
                {single ? null : <small>{item.name}</small>}
              </strong>
            ))}
          </div>
        ) : null}
      </div>
    </figure>
  );
}
