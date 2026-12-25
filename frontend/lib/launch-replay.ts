import type { PeopleData } from "../types/results";

export interface Talk {
  a: number;
  b: number;
  start: number;
  /** The person who learned of the product in this talk, if any. */
  informed: number | null;
}

export interface LaunchReplay {
  heardAt: number[];
  boughtAt: number[];
  talks: Talk[];
}

export const TALK_LENGTH = 0.3;

/** Steady pseudo-random number for a person, so a replay always looks the same. */
export function steady(person: number, salt: number): number {
  const value = Math.sin(person * 127.1 + salt * 311.7) * 43758.5453;
  return value - Math.floor(value);
}

/**
 * The engine records the round of each event. This spreads events inside their round
 * in the order the engine runs them: adverts, then talks, then purchases. At a whole
 * round the picture always equals the engine's own totals.
 */
export function buildReplay(people: PeopleData): LaunchReplay {
  const heardAt = people.heard_round.map((round, person) => {
    if (round === null) return Infinity;
    return round === 0 ? 0 : round - 1 + 0.02 + 0.1 * steady(person, 1);
  });
  const talks: Talk[] = [];
  people.talks.forEach((flat, index) => {
    const count = flat.length / 2;
    for (let item = 0; item < count; item += 1) {
      const a = flat[item * 2];
      const b = flat[item * 2 + 1];
      const start = index + 0.14 + 0.42 * (item / Math.max(1, count));
      let informed: number | null = null;
      for (const [listener, teller] of [[a, b], [b, a]]) {
        if (people.heard_round[listener] === index + 1 && people.heard_from[listener] === teller) {
          informed = listener;
          heardAt[listener] = start + TALK_LENGTH * 0.6;
        }
      }
      talks.push({ a, b, start, informed });
    }
  });
  const boughtAt = people.bought_round.map((round, person) =>
    round === null ? Infinity : round - 0.2 + 0.18 * steady(person, 2),
  );
  return { heardAt, boughtAt, talks };
}

/** How the news reached a person, starting with whoever saw the advert. */
export function pathTo(people: PeopleData, person: number): number[] {
  const path = [person];
  let teller = people.heard_from[person];
  while (teller !== null && teller !== undefined && teller >= 0 && !path.includes(teller)) {
    path.unshift(teller);
    teller = people.heard_from[teller];
  }
  return path;
}

export function toldBy(people: PeopleData, person: number): number[] {
  return people.heard_from.flatMap((teller, index) => (teller === person ? [index] : []));
}

/** "Homemaker, 34" */
export function personName(people: PeopleData, person: number): string {
  return `${people.occupations[people.occupation_codes[person]]}, ${people.ages[person]}`;
}
