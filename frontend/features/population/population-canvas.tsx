"use client";

import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent, type RefObject } from "react";

import { TALK_LENGTH, buildReplay, pathTo, steady, toldBy, type LaunchReplay } from "@/lib/launch-replay";
import { axisTop } from "@/lib/launch-format";
import { stepsFromAdvert } from "@/lib/launch-stats";
import { layoutByInterest, layoutBySteps, layoutGroups, type GroupLabel, type MapLayout, type Spot } from "@/lib/population-layout";
import { SPEECH_ROUNDS, speakingAt, speeches } from "@/lib/speech";
import type { PeopleData } from "@/types/results";

export const INTEREST = "Chance of buying";
export const TOWN = "Town";
export const STEPS = "How they heard";

interface PopulationCanvasProps {
  people: PeopleData;
  /** Current time in rounds. The parent moves it; the canvas only reads it. */
  clock: RefObject<number>;
  arrangement?: string;
  selected?: number | null;
  onSelect?: (person: number | null) => void;
  describe?: (person: number) => string;
  label: string;
  /** Before a run: everybody is still waiting to be asked. */
  waiting?: boolean;
  /** Shows what people said as they heard about it. */
  talking?: boolean;
}

const NAMES = ["screen", "unheard", "heard", "bought", "talk", "news", "text", "quiet", "axis"] as const;
type Colours = Record<(typeof NAMES)[number], string>;

/** The map is drawn on a canvas, so it reads the theme's colours itself. */
function readColours(): Colours {
  const style = getComputedStyle(document.documentElement);
  return Object.fromEntries(
    NAMES.map((name) => [name, style.getPropertyValue(name === "screen" ? "--screen" : `--map-${name}`).trim()]),
  ) as Colours;
}

const FONT = "'Segoe UI Variable Text', 'Segoe UI', system-ui, sans-serif";
const MOVE_MS = 900;

type AnyLayout = MapLayout & {
  ticks?: { x: number; value: number }[];
  base?: number;
  rings?: { x: number; y: number; radius: number }[];
};

function arrange(people: PeopleData, arrangement: string, width: number, height: number): AnyLayout {
  if (arrangement === INTEREST) {
    return layoutByInterest(people.intents, axisTop(Math.max(...people.intents)), width, height);
  }
  if (arrangement === STEPS) return layoutBySteps(stepsFromAdvert(people), width, height);
  const grouping = people.groupings.find((item) => item.name === arrangement);
  if (grouping) return layoutGroups(grouping.codes, grouping.labels, width, height);
  const towns = Array.from({ length: Math.max(0, ...people.towns) + 1 }, (_, town) => `Town ${town + 1}`);
  return layoutGroups(people.towns, towns, width, height);
}

function drawDots(
  context: CanvasRenderingContext2D,
  persons: number[],
  spots: Spot[],
  radius: number,
  colour: string,
) {
  context.fillStyle = colour;
  context.beginPath();
  for (const person of persons) {
    const spot = spots[person];
    context.moveTo(spot.x + radius, spot.y);
    context.arc(spot.x, spot.y, radius, 0, Math.PI * 2);
  }
  context.fill();
}

function line(context: CanvasRenderingContext2D, from: Spot, to: Spot, share = 1) {
  context.moveTo(from.x, from.y);
  context.lineTo(from.x + (to.x - from.x) * share, from.y + (to.y - from.y) * share);
}

/** A speech bubble above a person, or below when there is no room above. */
function drawSpeech(
  context: CanvasRenderingContext2D,
  colours: Colours,
  text: string,
  spot: Spot,
  dot: number,
  strength: number,
  width: number,
  taken: { x: number; y: number; w: number; h: number }[],
) {
  context.font = `13px ${FONT}`;
  const widest = Math.min(220, width * 0.6);
  const lines: string[] = [""];
  for (const word of text.split(" ")) {
    const joined = lines[lines.length - 1] ? `${lines[lines.length - 1]} ${word}` : word;
    if (context.measureText(joined).width > widest && lines[lines.length - 1]) lines.push(word);
    else lines[lines.length - 1] = joined;
  }
  const w = Math.max(...lines.map((item) => context.measureText(item).width)) + 22;
  const h = lines.length * 18 + 14;
  const above = spot.y - dot - 12 - h > 6;
  const box = {
    x: Math.max(8, Math.min(width - w - 8, spot.x - w / 2)),
    y: above ? spot.y - dot - 12 - h : spot.y + dot + 12,
    w,
    h,
  };
  if (taken.some((other) => box.x < other.x + other.w && other.x < box.x + box.w && box.y < other.y + other.h && other.y < box.y + box.h)) return;
  taken.push(box);
  context.globalAlpha = strength;
  context.fillStyle = colours.text;
  context.beginPath();
  context.roundRect(box.x, box.y, w, h, 9);
  const tip = Math.max(box.x + 14, Math.min(box.x + w - 14, spot.x));
  const edge = above ? box.y + h : box.y;
  context.moveTo(tip - 6, edge);
  context.lineTo(spot.x, above ? spot.y - dot - 4 : spot.y + dot + 4);
  context.lineTo(tip + 6, edge);
  context.fill();
  context.fillStyle = "#14181d";
  context.textAlign = "left";
  lines.forEach((item, index) => context.fillText(item, box.x + 11, box.y + 20 + index * 18));
  context.globalAlpha = 1;
}

function drawLabels(context: CanvasRenderingContext2D, colours: Colours, labels: GroupLabel[], total: number, width: number) {
  context.textAlign = "center";
  context.lineJoin = "round";
  context.lineWidth = 5;
  context.strokeStyle = colours.screen;
  const crowded = labels.length > 12;
  const taken: { left: number; right: number; y: number }[] = [];
  // Large groups are named first. A small one next to them keeps only its number, or nothing.
  for (const item of [...labels].sort((left, right) => right.count - left.count)) {
    // Towns have no real names, so with many of them the size is all that matters.
    if (crowded && item.count < total * 0.01) continue;
    const x = Math.max(44, Math.min(width - 44, item.x));
    context.font = `600 13px ${FONT}`;
    const half = Math.max(context.measureText(item.text).width, 24) / 2 + 5;
    const free = (reach: number) =>
      !taken.some((other) => x - reach < other.right && x + reach > other.left && Math.abs(other.y - item.y) < 30);
    if (!free(16)) continue;
    const named = !crowded && free(half);
    taken.push({ left: x - (named ? half : 16), right: x + (named ? half : 16), y: item.y });
    if (named) {
      context.fillStyle = colours.text;
      context.strokeText(item.text, x, item.y - 14);
      context.fillText(item.text, x, item.y - 14);
    }
    context.fillStyle = colours.quiet;
    context.font = `12px ${FONT}`;
    context.strokeText(item.count.toLocaleString(), x, item.y);
    context.fillText(item.count.toLocaleString(), x, item.y);
  }
}

export function PopulationCanvas({
  people,
  clock,
  arrangement = TOWN,
  selected = null,
  onSelect,
  describe,
  label,
  waiting = false,
  talking = false,
}: PopulationCanvasProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const spotsRef = useRef<Spot[]>([]);
  const dotRef = useRef(3);
  const settingsRef = useRef({ arrangement, selected, talking });
  const [hovered, setHovered] = useState<{ person: number; x: number; y: number; width: number } | null>(null);

  useEffect(() => {
    settingsRef.current = { arrangement, selected, talking };
  }, [arrangement, selected, talking]);

  useEffect(() => {
    const canvas = canvasRef.current;
    const context = canvas?.getContext("2d");
    if (!canvas || !context) return;
    const replay: LaunchReplay = buildReplay(people);
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const count = people.ids.length;
    const said = speeches(people, replay);
    let colours = readColours();
    let layout: AnyLayout | null = null;
    let layoutKey = "";
    let from: Spot[] = [];
    let movedAt = 0;
    let frame = 0;
    let lastPicture = "";
    const theme = new MutationObserver(() => {
      colours = readColours();
      lastPicture = "";
    });
    theme.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });

    function draw(now: number) {
      frame = requestAnimationFrame(draw);
      if (!canvas || !context) return;
      const width = canvas.clientWidth;
      const height = canvas.clientHeight;
      if (!width || !height) return;
      const settings = settingsRef.current;
      const key = `${settings.arrangement}/${width}/${height}`;
      if (key !== layoutKey || !layout) {
        // Resizing jumps to the new layout. Only a new arrangement walks people across.
        const resized = layoutKey === "" || layoutKey.startsWith(`${settings.arrangement}/`);
        const density = Math.min(2, window.devicePixelRatio || 1);
        canvas.width = Math.round(width * density);
        canvas.height = Math.round(height * density);
        context.setTransform(density, 0, 0, density, 0, 0);
        layout = arrange(people, settings.arrangement, width, height);
        from = resized || still || !spotsRef.current.length ? layout.spots : spotsRef.current;
        movedAt = now;
        layoutKey = key;
      }

      const progress = Math.min(1, (now - movedAt) / MOVE_MS);
      const time = clock.current;
      const picture = `${layoutKey}/${time}/${settings.selected}/${settings.talking}/${progress}/${waiting && !still ? now : 0}`;
      if (picture === lastPicture) return; // nothing moved, so keep the last frame
      lastPicture = picture;

      const ease = 1 - (1 - progress) ** 3;
      const spots = progress === 1
        ? layout.spots
        : layout.spots.map((spot, person) => ({
            x: from[person].x + (spot.x - from[person].x) * ease,
            y: from[person].y + (spot.y - from[person].y) * ease,
          }));
      spotsRef.current = spots;
      dotRef.current = layout.dot;
      const dot = layout.dot;

      context.fillStyle = colours.screen;
      context.fillRect(0, 0, width, height);
      if (progress === 1) {
        if (layout.rings) {
          context.strokeStyle = colours.axis;
          context.lineWidth = 1;
          for (const ring of layout.rings) {
            context.beginPath();
            context.arc(ring.x, ring.y, ring.radius, 0, Math.PI * 2);
            context.stroke();
          }
        }
        if (layout.ticks) {
          context.strokeStyle = colours.axis;
          context.lineWidth = 1;
          context.beginPath();
          line(context, { x: layout.ticks[0].x, y: layout.base! }, { x: layout.ticks.at(-1)!.x, y: layout.base! });
          context.stroke();
          context.fillStyle = colours.quiet;
          context.font = `12px ${FONT}`;
          context.textAlign = "center";
          for (const tick of layout.ticks) {
            context.fillText(`${Number((tick.value * 100).toFixed(1))}%`, tick.x, layout.base! + 18);
          }
        }
      }

      const chosen = settings.selected;
      const spotlight = chosen !== null ? new Set<number>([chosen]) : null;
      const chain: number[] = chosen !== null && replay.heardAt[chosen] <= time ? pathTo(people, chosen) : [];
      const told = chosen !== null ? toldBy(people, chosen).filter((person) => replay.heardAt[person] <= time) : [];
      if (spotlight && chosen !== null) {
        chain.forEach((person) => spotlight.add(person));
        told.forEach((person) => spotlight.add(person));
        for (const talk of replay.talks) {
          if (talk.start > time) break;
          if (talk.a === chosen) spotlight.add(talk.b);
          if (talk.b === chosen) spotlight.add(talk.a);
        }
      }

      if (!spotlight && progress === 1) {
        // Thousands of people hold hundreds of talks at once, so each line gets quieter.
        const busy = Math.min(1, Math.sqrt(400 / count));
        context.globalAlpha = 0.38 * busy ** 1.5;
        context.lineWidth = 1;
        context.strokeStyle = colours.talk;
        context.beginPath();
        for (const talk of replay.talks) {
          if (talk.start > time) break;
          if (time < talk.start + TALK_LENGTH && talk.informed === null) line(context, spots[talk.a], spots[talk.b]);
        }
        context.stroke();
        // Talks that carry the news to someone new are drawn from teller to listener.
        context.globalAlpha = 0.35 + 0.65 * busy ** 2;
        context.lineWidth = 0.8 + busy;
        context.strokeStyle = colours.news;
        context.beginPath();
        for (const talk of replay.talks) {
          if (talk.start > time) break;
          if (talk.informed === null || time > talk.start + TALK_LENGTH) continue;
          const teller = talk.informed === talk.a ? talk.b : talk.a;
          line(context, spots[teller], spots[talk.informed], Math.min(1, (time - talk.start) / (TALK_LENGTH * 0.6)));
        }
        context.stroke();
        context.globalAlpha = 1;
      }

      const stages: number[][] = [[], [], []];
      const faded: number[][] = [[], [], []];
      for (let person = 0; person < count; person += 1) {
        const stage = replay.boughtAt[person] <= time ? 2 : replay.heardAt[person] <= time ? 1 : 0;
        (spotlight && !spotlight.has(person) ? faded : stages)[stage].push(person);
      }
      const stageColours = [colours.unheard, colours.heard, colours.bought];
      const boughtSize = Math.max(dot * 1.35, 2.4);
      context.globalAlpha = 0.22;
      faded.forEach((persons, stage) => drawDots(context, persons, spots, stage === 2 ? boughtSize : dot, stageColours[stage]));
      context.globalAlpha = 1;
      drawDots(context, stages[0], spots, dot, stageColours[0]);
      drawDots(context, stages[1], spots, dot, stageColours[1]);
      // Buyers are larger and ringed, so the stage never depends on colour alone.
      drawDots(context, stages[2], spots, boughtSize + 1.6, colours.screen);
      drawDots(context, stages[2], spots, boughtSize, stageColours[2]);

      if (waiting && !still) {
        // People light up in turn, a few at a time. This shows waiting, not real progress.
        const lit = people.ids.filter((person) => (now / 2400 + steady(person, 5)) % 1 < 0.14);
        drawDots(context, lit, spots, dot * 1.15, colours.text);
      }

      if (!still && !spotlight) {
        context.lineWidth = 1.5;
        for (let person = 0; person < count; person += 1) {
          for (const [at, colour] of [[replay.heardAt[person], colours.heard], [replay.boughtAt[person], colours.bought]] as const) {
            const age = (time - at) / 0.4;
            if (at === 0 || age <= 0 || age >= 1) continue;
            context.globalAlpha = 1 - age;
            context.strokeStyle = colour;
            context.beginPath();
            context.arc(spots[person].x, spots[person].y, dot + 2 + age * (colour === colours.bought ? 16 : 8), 0, Math.PI * 2);
            context.stroke();
          }
        }
        context.globalAlpha = 1;
      }

      if (chosen !== null && spots[chosen]) {
        context.lineWidth = 1.6;
        context.strokeStyle = colours.news;
        context.beginPath();
        chain.slice(1).forEach((person, index) => line(context, spots[chain[index]], spots[person]));
        told.forEach((person) => line(context, spots[chosen], spots[person]));
        context.stroke();
        context.strokeStyle = "#ffffff";
        context.lineWidth = 2;
        context.beginPath();
        context.arc(spots[chosen].x, spots[chosen].y, Math.max(dot, boughtSize) + 4, 0, Math.PI * 2);
        context.stroke();
      }
      // Last, so that no line or dot covers a name.
      if (progress === 1 && layout.labels.length > (settings.arrangement === TOWN ? 1 : 0)) {
        drawLabels(context, colours, layout.labels, count, width);
      }
      if (settings.talking && chosen === null && progress === 1) {
        const taken: { x: number; y: number; w: number; h: number }[] = [];
        for (const item of speakingAt(said, time)) {
          const age = (time - item.at) / SPEECH_ROUNDS;
          drawSpeech(context, colours, item.text, spots[item.person], dot, Math.min(1, age * 8, (1 - age) * 6), width, taken);
        }
      }
    }

    frame = requestAnimationFrame(draw);
    return () => {
      cancelAnimationFrame(frame);
      theme.disconnect();
    };
  }, [people, clock, waiting]);

  function nearest(event: PointerEvent<HTMLCanvasElement>) {
    const box = event.currentTarget.getBoundingClientRect();
    const x = event.clientX - box.left;
    const y = event.clientY - box.top;
    let person = -1;
    let distance = Math.max(12, dotRef.current * 2) ** 2;
    spotsRef.current.forEach((spot, index) => {
      const gap = (spot.x - x) ** 2 + (spot.y - y) ** 2;
      if (gap < distance) {
        distance = gap;
        person = index;
      }
    });
    return person < 0 ? null : { person, ...spotsRef.current[person], width: box.width };
  }

  function onKey(event: KeyboardEvent<HTMLCanvasElement>) {
    if (!onSelect) return;
    if (event.key === "Escape") onSelect(null);
    const step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    if (!step) return;
    event.preventDefault();
    const size = people.ids.length;
    onSelect(selected === null ? 0 : (selected + step + size) % size);
  }

  return (
    <div className="crowdScreen">
      <canvas
        ref={canvasRef}
        role="img"
        aria-label={label}
        tabIndex={onSelect ? 0 : undefined}
        className={onSelect ? "crowdInteractive" : undefined}
        onPointerMove={describe ? (event) => setHovered(nearest(event)) : undefined}
        onPointerLeave={() => setHovered(null)}
        onClick={onSelect ? (event) => {
          const found = nearest(event as unknown as PointerEvent<HTMLCanvasElement>);
          onSelect(found && found.person !== selected ? found.person : null);
        } : undefined}
        onKeyDown={onKey}
      />
      {hovered && describe ? (
        <div
          className="crowdTooltip"
          style={{ left: Math.max(90, Math.min(hovered.width - 90, hovered.x)), top: hovered.y }}
        >
          {describe(hovered.person)}
        </div>
      ) : null}
    </div>
  );
}
