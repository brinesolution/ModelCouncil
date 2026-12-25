"use client";

import { useMemo, useState } from "react";

import { concentration, mindsChanged, newsByRound, topSpreaders, type Concentration, type MindsChanged, type NewsRound } from "@/lib/launch-stats";
import { sharePercent } from "@/lib/launch-format";
import { personName } from "@/lib/launch-replay";
import type { PeopleData } from "@/types/results";

const WIDTH = 480;
const HEIGHT = 220;
const LEFT = 46;
const RIGHT = 14;
const TOP = 14;
const BOTTOM = 32;

function countTop(value: number): number {
  const steps = [5, 10, 20, 30, 40, 60, 80, 100, 150, 200, 300, 400, 600, 800, 1000, 1500, 2000, 3000, 5000];
  return steps.find((step) => step >= value) ?? value;
}

function NewsChart({ news, dayOf }: { news: NewsRound[]; dayOf: (round: number) => number }) {
  const [hovered, setHovered] = useState<number | null>(null);
  const top = countTop(Math.max(1, ...news.map((item) => item.adverts + item.people)));
  const step = (WIDTH - LEFT - RIGHT) / news.length;
  const y = (value: number) => TOP + (1 - value / top) * (HEIGHT - TOP - BOTTOM);
  const width = Math.max(1.5, Math.min(24, step - 2));
  const shown = hovered !== null ? news[hovered] : null;
  return (
    <figure className="growthChart">
      <figcaption>
        <h3>How the news arrived</h3>
        <p>People hearing of it for the first time, by day</p>
      </figcaption>
      <ul className="legend">
        <li className="toneThird"><i aria-hidden="true" />From an advert</li>
        <li className="toneHeard"><i aria-hidden="true" />From another person</li>
      </ul>
      <div className="growthPlot">
        <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="img" aria-label={`People hearing for the first time. From adverts ${news.reduce((sum, item) => sum + item.adverts, 0)}, from other people ${news.reduce((sum, item) => sum + item.people, 0)}`}>
          {[0, top / 2, top].map((value) => (
            <g key={value}>
              <line x1={LEFT} x2={WIDTH - RIGHT} y1={y(value)} y2={y(value)} className="growthGrid" />
              <text x={LEFT - 8} y={y(value) + 4} textAnchor="end" className="growthTick">{Number(value.toFixed(1)).toLocaleString("en-US")}</text>
            </g>
          ))}
          {news.map((item, index) => {
            const x = LEFT + index * step + (step - width) / 2;
            const split = y(item.adverts);
            const gap = item.adverts && item.people ? 1.5 : 0;
            return (
              <g key={item.round} opacity={hovered === null || hovered === index ? 1 : 0.45}>
                {item.adverts ? <rect x={x} y={split} width={width} height={y(0) - split} rx={Math.min(3, width / 3)} className="toneThird barFill" /> : null}
                {item.people ? <rect x={x} y={y(item.adverts + item.people)} width={width} height={Math.max(0.5, split - y(item.adverts + item.people) - gap)} rx={Math.min(3, width / 3)} className="toneHeard barFill" /> : null}
                <rect x={LEFT + index * step} y={0} width={step} height={HEIGHT} fill="transparent" onPointerEnter={() => setHovered(index)} onPointerLeave={() => setHovered(null)} />
              </g>
            );
          })}
          <text x={LEFT} y={HEIGHT - 8} className="growthTick">Launch</text>
          <text x={WIDTH - RIGHT} y={HEIGHT - 8} textAnchor="end" className="growthTick">Day {dayOf(news.length - 1)}</text>
        </svg>
        {shown ? (
          <div className="growthTooltip" role="status" style={{ left: `${Math.max(18, Math.min(80, ((LEFT + (hovered! + 0.5) * step) / WIDTH) * 100))}%` }}>
            <span>{shown.round === 0 ? "Launch" : `Day ${dayOf(shown.round)}`}</span>
            <strong className="toneThird"><i aria-hidden="true" />{shown.adverts}<small>from adverts</small></strong>
            <strong className="toneHeard"><i aria-hidden="true" />{shown.people}<small>from people</small></strong>
          </div>
        ) : null}
      </div>
    </figure>
  );
}

function MindsChart({ minds }: { minds: MindsChanged }) {
  const [hovered, setHovered] = useState<number | null>(null);
  const total = minds.warmer + minds.same + minds.cooler;
  const top = Math.max(...minds.bands.map((band) => band.people));
  const step = (WIDTH - 24) / minds.bands.length;
  const y = (value: number) => TOP + 18 + (1 - value / top) * (HEIGHT - TOP - 18 - BOTTOM);
  const words = (points: number) => (points === 0 ? "about the same" : `${Math.abs(points)} points ${points > 0 ? "keener" : "cooler"}`);
  return (
    <figure className="growthChart">
      <figcaption>
        <h3>Minds changed by talking</h3>
        <p>
          Average chance went from {sharePercent(minds.before)} to {sharePercent(minds.after)}. {sharePercent(minds.warmer / total)} of people grew keener by more than {minds.still} {minds.still === 1 ? "point" : "points"}, {sharePercent(minds.cooler / total)} cooler
        </p>
      </figcaption>
      <div className="growthPlot">
        <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="img" aria-label={`${minds.warmer} people grew keener, ${minds.same} stayed about the same, ${minds.cooler} grew cooler`}>
          <line x1={12} x2={WIDTH - 12} y1={y(0)} y2={y(0)} className="growthGrid" />
          {minds.bands.map((band, index) => (
            <g key={band.points}>
              <rect
                x={12 + index * step + 1.5}
                y={y(band.people)}
                width={Math.max(2, step - 3)}
                height={y(0) - y(band.people)}
                rx={3}
                className={`${band.points > 0 ? "toneBought" : "toneUnheard"} barFill`}
                opacity={hovered === null || hovered === index ? 1 : 0.45}
              />
              {band.people === top ? <text x={12 + (index + 0.5) * step} y={y(band.people) - 7} textAnchor="middle" className="growthEnd">{band.people}</text> : null}
              <rect x={12 + index * step} y={0} width={step} height={HEIGHT} fill="transparent" onPointerEnter={() => setHovered(index)} onPointerLeave={() => setHovered(null)} />
            </g>
          ))}
          <text x={12} y={HEIGHT - 8} className="growthTick">Cooler</text>
          <text x={WIDTH / 2} y={HEIGHT - 8} textAnchor="middle" className="growthTick">No change</text>
          <text x={WIDTH - 12} y={HEIGHT - 8} textAnchor="end" className="growthTick">Keener</text>
        </svg>
        {hovered !== null ? (
          <div className="growthTooltip" role="status" style={{ left: `${Math.max(18, Math.min(80, ((12 + (hovered + 0.5) * step) / WIDTH) * 100))}%` }}>
            <span>{words(minds.bands[hovered].points)}</span>
            <strong>{minds.bands[hovered].people.toLocaleString("en-US")} people</strong>
          </div>
        ) : null}
      </div>
    </figure>
  );
}

function ConcentrationChart({ data }: { data: Concentration }) {
  const [hovered, setHovered] = useState<number | null>(null);
  const x = (index: number) => LEFT + (index / 20) * (WIDTH - LEFT - RIGHT);
  const y = (value: number) => TOP + (1 - value) * (HEIGHT - TOP - BOTTOM);
  const line = data.curve.map((value, index) => `${x(index).toFixed(1)},${y(value).toFixed(1)}`).join(" ");
  return (
    <figure className="growthChart toneBought">
      <figcaption>
        <h3>How few people carry the demand</h3>
        <p>The keenest fifth make up {sharePercent(data.topFifth)} of expected buying. Half comes from {sharePercent(data.halfFrom)} of people</p>
      </figcaption>
      <div className="growthPlot">
        <svg
          viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
          role="img"
          aria-label={`Keenest fifth of people: ${sharePercent(data.topFifth)} of expected buying`}
          onPointerMove={(event) => {
            const box = event.currentTarget.getBoundingClientRect();
            const at = (((event.clientX - box.left) / box.width) * WIDTH - LEFT) / (WIDTH - LEFT - RIGHT);
            setHovered(Math.max(0, Math.min(20, Math.round(at * 20))));
          }}
          onPointerLeave={() => setHovered(null)}
        >
          {[0, 0.5, 1].map((value) => (
            <g key={value}>
              <line x1={LEFT} x2={WIDTH - RIGHT} y1={y(value)} y2={y(value)} className="growthGrid" />
              <text x={LEFT - 8} y={y(value) + 4} textAnchor="end" className="growthTick">{value * 100}%</text>
            </g>
          ))}
          <line x1={x(0)} y1={y(0)} x2={x(20)} y2={y(1)} className="growthCursor" />
          <polygon points={`${x(0)},${y(0)} ${line} ${x(20)},${y(0)}`} className="growthArea" />
          <polyline points={line} className="growthLine" />
          <circle cx={x(hovered ?? 4)} cy={y(data.curve[hovered ?? 4])} r="4.5" className="growthDot" />
          <text x={LEFT} y={HEIGHT - 8} className="growthTick">Keenest people</text>
          <text x={WIDTH - RIGHT} y={HEIGHT - 8} textAnchor="end" className="growthTick">Everybody</text>
        </svg>
        {hovered !== null ? (
          <div className="growthTooltip" role="status" style={{ left: `${Math.max(18, Math.min(80, (x(hovered) / WIDTH) * 100))}%` }}>
            <span>Keenest {hovered * 5}% of people</span>
            <strong>{sharePercent(data.curve[hovered])} of buying</strong>
          </div>
        ) : null}
      </div>
    </figure>
  );
}

export function SpreadSection({
  people,
  rounds,
  dayOf,
  onShowPerson,
}: {
  people: PeopleData;
  rounds: number;
  dayOf: (round: number) => number;
  onShowPerson: (person: number) => void;
}) {
  const news = useMemo(() => newsByRound(people, rounds), [people, rounds]);
  const minds = useMemo(() => mindsChanged(people), [people]);
  const demand = useMemo(() => concentration(people.intents), [people]);
  const spreaders = useMemo(() => topSpreaders(people, 5), [people]);
  const fromPeople = news.reduce((sum, item) => sum + item.people, 0);
  const all = news.reduce((sum, item) => sum + item.people + item.adverts, 0);

  return (
    <section className="panel" id="spread" aria-labelledby="spread-title">
      <div className="sectionTop">
        <div>
          <h2 id="spread-title">How it spread</h2>
          <p>{all ? `${sharePercent(fromPeople / all)} of those who heard of it heard it from another person.` : "Nobody heard of it."}</p>
        </div>
      </div>
      <div className="chartPair">
        <NewsChart news={news} dayOf={dayOf} />
        {minds ? <MindsChart minds={minds} /> : null}
        {demand ? <ConcentrationChart data={demand} /> : null}
        {spreaders.length ? (
          <div className="spreaders">
            <h3>Who passed it on the most</h3>
            <p>Counting everybody further down the chain</p>
            <ol>
              {spreaders.map((item) => (
                <li key={item.person}>
                  <button type="button" onClick={() => onShowPerson(item.person)}>
                    <span>{personName(people, item.person)}<small>told {item.told} directly</small></span>
                    <strong>{item.reached}<small> reached</small></strong>
                  </button>
                </li>
              ))}
            </ol>
          </div>
        ) : null}
      </div>
    </section>
  );
}
