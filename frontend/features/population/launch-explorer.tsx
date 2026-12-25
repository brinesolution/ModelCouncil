"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { GrowthChart } from "@/features/charts/growth-chart";
import { PersonCard } from "@/features/population/person-card";
import { INTEREST, PopulationCanvas, STEPS, TOWN } from "@/features/population/population-canvas";
import { sharePercent } from "@/lib/launch-format";
import { buildReplay, personName } from "@/lib/launch-replay";
import type { PeopleData, SimulationRunResponse } from "@/types/results";

/** A whole launch plays in about this long, whatever the number of rounds. */
const REPLAY_MS = 20_000;
const SPEEDS = [1, 2, 4];

const NOTES: Record<string, string> = {
  [TOWN]: "Each cluster is one simulated town. Lines are conversations. Bright lines carry the news to someone who had not heard.",
  [STEPS]: "The middle saw an advert. Each ring further out heard it from the ring before.",
  [INTEREST]: "People stand from left to right by their chance of buying at the end of the run.",
};

interface LaunchExplorerProps {
  result: SimulationRunResponse;
  people: PeopleData;
  selected: number | null;
  onSelect: (person: number | null) => void;
}

export function LaunchExplorer({ result, people, selected, onSelect }: LaunchExplorerProps) {
  const rounds = result.rounds;
  const windowDays = result.market?.window_days ?? rounds;
  const roundMs = Math.max(350, Math.min(1600, REPLAY_MS / rounds));
  const clock = useRef(rounds);
  const stage = useRef<HTMLDivElement>(null);
  const [time, setTime] = useState(rounds);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const [arrangement, setArrangement] = useState(TOWN);
  const [speech, setSpeech] = useState(true);
  const replay = useMemo(() => buildReplay(people), [people]);
  const dayOf = useCallback((round: number) => Math.round((round / rounds) * windowDays), [rounds, windowDays]);

  const moveTo = useCallback((next: number) => {
    clock.current = next;
    setTime(next);
  }, []);

  const play = useCallback(() => {
    if (clock.current >= rounds) moveTo(0);
    onSelect(null);
    setPlaying(true);
  }, [moveTo, onSelect, rounds]);

  // Play once when the map first comes into view, unless the user prefers less motion.
  useEffect(() => {
    const element = stage.current;
    if (!element || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (!entry.isIntersecting) return;
        observer.disconnect();
        play();
      },
      { threshold: 0.55 },
    );
    observer.observe(element);
    return () => observer.disconnect();
  }, [play]);

  useEffect(() => {
    if (!playing) return;
    let frame = 0;
    let previous = performance.now();
    let shown = 0;
    const step = (now: number) => {
      clock.current = Math.min(rounds, clock.current + ((now - previous) / roundMs) * speed);
      previous = now;
      // The canvas follows the clock every frame. The numbers need far fewer updates.
      if (now - shown > 90 || clock.current >= rounds) {
        shown = now;
        setTime(clock.current);
      }
      if (clock.current >= rounds) {
        setPlaying(false);
        return;
      }
      frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [playing, roundMs, rounds, speed]);

  const choose = useCallback((person: number | null) => {
    setPlaying(false);
    onSelect(person);
  }, [onSelect]);

  const total = people.ids.length;
  const bought = replay.boughtAt.filter((at) => at <= time).length;
  const heard = replay.heardAt.filter((at) => at <= time).length;
  const day = Math.round((time / rounds) * windowDays);
  const buyers = useMemo(
    () => replay.boughtAt
      .map((at, person) => ({ at, person }))
      .filter((item) => item.at < Infinity)
      .sort((left, right) => right.at - left.at),
    [replay],
  );
  const latest = buyers.filter((item) => item.at <= time).slice(0, 4);
  const arrangements = [
    TOWN,
    STEPS,
    ...people.groupings.map((item) => item.name).filter((name) => name !== "Place"),
    INTEREST,
  ];
  const canTalk = Object.keys(people.quotes).length > 0;

  const describe = useCallback((person: number) => {
    const stageName = replay.boughtAt[person] <= clock.current
      ? "bought it"
      : replay.heardAt[person] <= clock.current ? "has heard of it" : "has not heard of it";
    return `${personName(people, person)}: ${stageName}`;
  }, [people, replay]);

  const stages = [
    { name: "Bought it", tone: "toneBought", count: bought },
    { name: "Heard of it", tone: "toneHeard", count: heard - bought },
    { name: "Not heard yet", tone: "toneUnheard", count: total - heard },
  ];

  return (
    <section className="panel explorer" id="map" aria-labelledby="explorer-title">
      <div className="sectionTop">
        <div>
          <h2 id="explorer-title">Watch the launch</h2>
          <p>Each dot is one of the {total.toLocaleString("en-US")} people in this run. Select one to read their story.</p>
        </div>
      </div>
      <fieldset className="choice arrange">
        <legend>Group people by</legend>
        <div className="choiceRow">
          {arrangements.map((name) => (
            <label key={name}>
              <input type="radio" name="arrangement" checked={arrangement === name} onChange={() => setArrangement(name)} />
              <span>{name}</span>
            </label>
          ))}
        </div>
      </fieldset>

      <div className="explorerBody">
        <div className="explorerStage" ref={stage}>
          <PopulationCanvas
            people={people}
            clock={clock}
            arrangement={arrangement}
            selected={selected}
            onSelect={choose}
            describe={describe}
            talking={speech && time < rounds}
            label={`Map of ${total} people on day ${day}: ${bought} bought it, ${heard - bought} heard of it, ${total - heard} have not heard yet. Use the left and right arrow keys to go through people.`}
          />
          <div className="transport">
            <button type="button" className="playButton" onClick={() => (playing ? setPlaying(false) : play())}>
              <svg viewBox="0 0 16 16" aria-hidden="true">
                {playing ? <path d="M3 2h4v12H3zM9 2h4v12H9z" /> : <path d="M3 1.5v13l11-6.5z" />}
              </svg>
              {playing ? "Pause" : "Play"}
            </button>
            <input
              type="range"
              min={0}
              max={rounds}
              step={0.05}
              value={time}
              aria-label="Day of the launch"
              aria-valuetext={`Day ${day}`}
              style={{ backgroundSize: `${(time / rounds) * 100}% 100%` }}
              onChange={(event) => { setPlaying(false); moveTo(Number(event.target.value)); }}
            />
            <div className="speeds" role="group" aria-label="Playback speed">
              {SPEEDS.map((value) => (
                <button key={value} type="button" aria-pressed={speed === value} onClick={() => setSpeed(value)}>{value}×</button>
              ))}
              {canTalk ? (
                <button type="button" aria-pressed={speech} onClick={() => setSpeech(!speech)}>Quotes</button>
              ) : null}
            </div>
          </div>
        </div>

        <div className="explorerSide">
          {selected !== null ? (
            <PersonCard people={people} person={selected} dayOf={dayOf} onSelect={onSelect} />
          ) : (
            <>
              <p className="explorerDay">{day === 0 ? "Launch day" : `Day ${day}`}</p>
              <ul className="stageCounts">
                {stages.map((item) => (
                  <li key={item.name} className={item.tone}>
                    <i aria-hidden="true" />
                    <span>{item.name}</span>
                    <strong>{item.count.toLocaleString("en-US")}</strong>
                    <small>{sharePercent(item.count / total)}</small>
                  </li>
                ))}
              </ul>
              <div className="stageBar" aria-hidden="true">
                {stages.map((item) => (
                  <i key={item.name} className={item.tone} style={{ flexGrow: item.count }} />
                ))}
              </div>
              <h3>Latest buyers</h3>
              {latest.length ? (
                <ul className="buyerList">
                  {latest.map(({ person }) => (
                    <li key={person}>
                      <button type="button" onClick={() => choose(person)}>
                        <span>{personName(people, person)}</span>
                        <small>Day {dayOf(people.bought_round[person] ?? 0)}</small>
                      </button>
                    </li>
                  ))}
                </ul>
              ) : <p className="hint">Nobody has bought it yet.</p>}
            </>
          )}
        </div>
      </div>

      <p className="hint">
        {NOTES[arrangement] ?? "Clusters are drawn at the same density, so a larger cluster means more people."}
      </p>

      <div className="chartPair">
        <GrowthChart
          title="Heard of it"
          description="Share of people who know the product exists, buyers included"
          series={[{ name: "Heard of it", tone: "toneHeard", values: result.timeline.map((point) => point.aware_share ?? 0), days: windowDays }]}
          playDay={day}
        />
        <GrowthChart
          title="Bought it"
          description="Share of people who have bought it"
          series={[{ name: "Bought it", tone: "toneBought", values: result.timeline.map((point) => point.buyer_share ?? 0), days: windowDays }]}
          playDay={day}
        />
      </div>
    </section>
  );
}
