import type { Census, Grouping, PeopleData, PricePoint, Scenario, SimulationRunResponse, WhatIf } from "../types/results";

/** Statistics worked out in the browser from the people of a finished run. */

/** Groups smaller than this swing too much on one person to be read on their own. */
export const SMALL_GROUP = 12;

export function mean(values: number[]): number {
  return values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : 0;
}

/* Two traits at once ------------------------------------------------------- */

export interface CrossCell {
  size: number;
  intent: number;
  bought: number;
  heard: number;
}

export function crossTable(people: PeopleData, rows: Grouping, columns: Grouping): CrossCell[][] {
  const cells = rows.labels.map(() =>
    columns.labels.map((): CrossCell => ({ size: 0, intent: 0, bought: 0, heard: 0 })),
  );
  people.ids.forEach((_, person) => {
    const cell = cells[rows.codes[person]][columns.codes[person]];
    cell.size += 1;
    cell.intent += people.intents[person];
    cell.bought += people.bought_round[person] === null ? 0 : 1;
    cell.heard += people.heard_round[person] === null ? 0 : 1;
  });
  for (const cell of cells.flat()) {
    if (!cell.size) continue;
    cell.intent /= cell.size;
    cell.bought /= cell.size;
    cell.heard /= cell.size;
  }
  return cells;
}

/** The pair of groups that stands out most, for a one-line reading of the grid. */
export function strongestCell(cells: CrossCell[][]): { row: number; column: number; cell: CrossCell } | null {
  let best: { row: number; column: number; cell: CrossCell } | null = null;
  cells.forEach((line, row) =>
    line.forEach((cell, column) => {
      if (cell.size >= SMALL_GROUP && (!best || cell.intent > best.cell.intent)) best = { row, column, cell };
    }),
  );
  return best;
}

/* What talking changed ----------------------------------------------------- */

export interface MindBand {
  /** Middle of the band, in points of chance. */
  points: number;
  people: number;
}

export interface MindsChanged {
  warmer: number;
  same: number;
  cooler: number;
  before: number;
  after: number;
  /** Moves up to this many points either way count as no change. */
  still: number;
  bands: MindBand[];
}


export function mindsChanged(people: PeopleData): MindsChanged | null {
  if (!people.first_intents?.length) return null;
  // Only people who heard of it had anything to change their mind about.
  const moved = people.ids
    .map((_, person) => person)
    .filter((person) => people.heard_round[person] !== null)
    .map((person) => (people.intents[person] - people.first_intents![person]) * 100);
  if (!moved.length) return null;
  const heard = people.ids.map((_, person) => person).filter((person) => people.heard_round[person] !== null);
  // A few people swing a lot. They are gathered at the ends, so the rest stays readable.
  const sizes = moved.map(Math.abs).sort((left, right) => left - right);
  const reach = sizes[Math.floor((sizes.length - 1) * 0.97)];
  const width = Math.max(1, Math.ceil(reach / 6));
  const half = Math.max(2, Math.ceil(reach / width));
  const bands = Array.from({ length: half * 2 + 1 }, (_, index) => ({ points: (index - half) * width, people: 0 }));
  for (const value of moved) {
    const index = Math.max(0, Math.min(bands.length - 1, Math.round(value / width) + half));
    bands[index].people += 1;
  }
  const count = (wanted: (points: number) => boolean) =>
    bands.filter((band) => wanted(band.points)).reduce((sum, band) => sum + band.people, 0);
  return {
    warmer: count((points) => points > 0),
    same: count((points) => points === 0),
    cooler: count((points) => points < 0),
    still: width / 2,
    before: mean(heard.map((person) => people.first_intents![person])),
    after: mean(heard.map((person) => people.intents[person])),
    bands,
  };
}

/* How few people carry the demand ------------------------------------------ */

export interface Concentration {
  /** Share of all expected buying that comes from the keenest people, at 0%, 5%, ... 100% of people. */
  curve: number[];
  topFifth: number;
  /** Smallest share of people that makes up half of the expected buying. */
  halfFrom: number;
}

export function concentration(intents: number[]): Concentration | null {
  const total = intents.reduce((sum, value) => sum + value, 0);
  if (intents.length < 10 || total <= 0) return null;
  const sorted = [...intents].sort((left, right) => right - left);
  const running = [0];
  sorted.forEach((value) => running.push(running[running.length - 1] + value / total));
  const at = (share: number) => {
    const position = share * sorted.length;
    const low = Math.floor(position);
    const high = Math.min(sorted.length, low + 1);
    return running[low] + (running[high] - running[low]) * (position - low);
  };
  return {
    curve: Array.from({ length: 21 }, (_, step) => Math.min(1, at(step / 20))),
    topFifth: at(0.2),
    halfFrom: running.findIndex((value) => value >= 0.5) / sorted.length,
  };
}

/* How the news travelled ---------------------------------------------------- */

/** Steps between an advert and each person. 0 saw the advert, null never heard. */
export function stepsFromAdvert(people: PeopleData): (number | null)[] {
  const steps: (number | null)[] = people.ids.map(() => null);
  const order = people.ids
    .map((_, person) => person)
    .filter((person) => people.heard_round[person] !== null)
    .sort((left, right) => people.heard_round[left]! - people.heard_round[right]!);
  const visiting = new Set<number>();
  const find = (person: number): number => {
    const known = steps[person];
    if (known !== null) return known;
    const teller = people.heard_from[person];
    if (teller === null || teller < 0 || visiting.has(teller)) return 0;
    visiting.add(person);
    const value = find(teller) + 1;
    visiting.delete(person);
    return value;
  };
  for (const person of order) steps[person] = find(person);
  return steps;
}

export interface NewsRound {
  round: number;
  adverts: number;
  people: number;
}

export function newsByRound(people: PeopleData, rounds: number): NewsRound[] {
  const result = Array.from({ length: rounds + 1 }, (_, round) => ({ round, adverts: 0, people: 0 }));
  people.heard_round.forEach((round, person) => {
    if (round === null || round > rounds) return;
    result[round][(people.heard_from[person] ?? -1) < 0 ? "adverts" : "people"] += 1;
  });
  return result;
}

/** People whose telling set off the longest reach, counting everybody further down the chain. */
export function topSpreaders(people: PeopleData, count: number): { person: number; told: number; reached: number }[] {
  const told: number[][] = people.ids.map(() => []);
  people.heard_from.forEach((teller, person) => {
    if (teller !== null && teller >= 0 && teller !== person) told[teller].push(person);
  });
  const reach = (person: number): number => {
    const seen = new Set([person]);
    const queue = [person];
    while (queue.length) {
      for (const next of told[queue.pop()!]) {
        if (!seen.has(next)) {
          seen.add(next);
          queue.push(next);
        }
      }
    }
    return seen.size - 1;
  };
  return told
    .map((direct, person) => ({ person, told: direct.length, reached: direct.length ? reach(person) : 0 }))
    .filter((item) => item.reached > 0)
    .sort((left, right) => right.reached - left.reached || right.told - left.told)
    .slice(0, count);
}

/* What-if and price ---------------------------------------------------------- */

export type Certainty = "better" | "worse" | "unclear";

export function certainty(scenario: Scenario): Certainty {
  if (scenario.change_low > 0) return "better";
  if (scenario.change_high < 0) return "worse";
  return "unclear";
}

/** Buyers per 1,000 people, which stays readable when shares are tiny. */
export function perThousand(share: number): number {
  return share * 1000;
}

export function sortedScenarios(whatIf: WhatIf): Scenario[] {
  return [...whatIf.scenarios].sort((left, right) => right.change - left.change);
}

export interface PriceMoney {
  price: number;
  buyers: number;
  buyersLow: number;
  buyersHigh: number;
  revenue: number;
  profit: number;
}

/** Buyers, revenue and profit per 1,000 people at each price. */
export function priceMoney(
  points: PricePoint[],
  now: { low: number; middle: number; high: number },
  cost: number,
): PriceMoney[] {
  return points.map((point) => {
    const buyers = perThousand(now.middle) * point.index;
    return {
      price: point.price,
      buyers,
      // Both doubts together: how many buy today, and how much the price moves that.
      buyersLow: perThousand(now.low) * point.index_low,
      buyersHigh: perThousand(now.high) * point.index_high,
      revenue: buyers * point.price,
      profit: buyers * (point.price - cost),
    };
  });
}

export function bestBy(rows: PriceMoney[], key: "revenue" | "profit"): PriceMoney | null {
  return rows.length ? rows.reduce((best, row) => (row[key] > best[key] ? row : best)) : null;
}

/* Comparing runs ------------------------------------------------------------- */

export interface Comparable {
  name: string;
  value: number;
  range: [number, number] | null;
}

/** Says a run is ahead only when its range sits clear of every other one. */
export function compareRuns(runs: Comparable[]): { leader: Comparable; clear: boolean } | null {
  if (runs.length < 2) return null;
  const leader = runs.reduce((best, run) => (run.value > best.value ? run : best));
  const clear = runs.every((run) =>
    run === leader || (leader.range !== null && run.range !== null && leader.range[0] > run.range[1]),
  );
  return { leader, clear };
}

/* Who they are ---------------------------------------------------------------- */

export function countGroups(census: Pick<Census, "groupings">): { name: string; rows: { label: string; size: number }[] }[] {
  return census.groupings.map((grouping) => {
    const sizes = grouping.labels.map(() => 0);
    grouping.codes.forEach((code) => { sizes[code] += 1; });
    return { name: grouping.name, rows: grouping.labels.map((label, index) => ({ label, size: sizes[index] })) };
  });
}

/* Export ----------------------------------------------------------------------- */

type Cell = string | number | boolean | null | undefined;

/** Text from a pitch could start with "=" and run as a formula in a spreadsheet. */
function csvCell(value: Cell): string {
  if (value === null || value === undefined) return "";
  if (typeof value === "number" || typeof value === "boolean") return String(value);
  const safe = /^[=+\-@\t\r]/.test(value) ? `'${value}` : value;
  return /[",\n\r]/.test(safe) ? `"${safe.replaceAll('"', '""')}"` : safe;
}

export function toCsv(rows: Cell[][]): string {
  return rows.map((row) => row.map(csvCell).join(",")).join("\r\n");
}

export function peopleRows(result: SimulationRunResponse, people: PeopleData, dayOf: (round: number) => number): Cell[][] {
  const steps = stepsFromAdvert(people);
  const asked = new Set(people.asked ?? []);
  const cancelled = new Set(people.cancelled ?? []);
  const day = (round: number | null) => (round === null ? null : dayOf(round));
  return [
    [
      "person", "age", "occupation", "youngest_child_age", ...people.groupings.map((item) => item.name.toLowerCase()), "town",
      "first_chance_of_buying", "final_chance_of_buying", "answered_directly", "main_reason", "quote",
      "heard_day", "steps_from_advert", "bought_day", "happy_with_it", "cancelled",
    ],
    ...people.ids.map((id, person) => [
      id,
      people.ages[person],
      people.occupations[people.occupation_codes[person]],
      people.child_ages[person],
      ...people.groupings.map((item) => item.labels[item.codes[person]]),
      people.towns[person] + 1,
      people.first_intents?.[person] ?? null,
      people.intents[person],
      people.asked ? asked.has(person) : null,
      people.reason_codes[person] === null ? null : people.reasons[people.reason_codes[person]!],
      people.quotes[person] ?? null,
      day(people.heard_round[person]),
      steps[person],
      day(people.bought_round[person]),
      people.satisfied[person],
      people.cancelled ? cancelled.has(person) : null,
    ]),
  ];
}
