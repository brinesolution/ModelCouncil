import type { Census, PeopleData } from "../types/results";
import { steady } from "./launch-replay.ts";

const TOWNS = [0.38, 0.72, 0.9, 1];

const nobodyKnown = (size: number): Census => {
  const people = Array.from({ length: size }, (_, person) => person);
  return {
    ages: people.map(() => 30),
    occupations: ["Person"],
    occupation_codes: people.map(() => 0),
    child_ages: people.map(() => null),
    groupings: [],
    towns: people.map(() => 0),
  };
};

/** People nobody has told anything yet, for previews before a run. */
export function waitingCrowd(size: number, census?: Census): PeopleData {
  const people = Array.from({ length: size }, (_, person) => person);
  return {
    ids: people,
    ...(census ?? nobodyKnown(size)),
    intents: people.map(() => 0),
    heard_round: people.map(() => null),
    heard_from: people.map(() => null),
    bought_round: people.map(() => null),
    satisfied: people.map(() => null),
    reasons: [],
    reason_codes: people.map(() => null),
    quotes: {},
    talks: [],
  };
}

/** A made-up launch for the home page. It is labelled as an example there. */
export function exampleLaunch(size: number, rounds: number): PeopleData {
  const people = waitingCrowd(size);
  people.towns = people.ids.map((person) => TOWNS.findIndex((edge) => steady(person, 3) <= edge));
  for (let person = 0; person < size; person += 1) {
    if (steady(person, 4) < 0.03) {
      people.heard_round[person] = 0;
      people.heard_from[person] = -1;
    }
  }
  for (let round = 1; round <= rounds; round += 1) {
    const flat: number[] = [];
    for (let person = 0; person < size; person += 1) {
      const heard = people.heard_round[person];
      if (heard === null || heard >= round) continue;
      if (steady(person, round + 10) < 0.2) {
        let other = Math.floor(steady(person, round + 50) * size);
        // Most people talk to somebody in their own town.
        for (let tries = 0; tries < 6 && people.towns[other] !== people.towns[person]; tries += 1) {
          if (steady(person, round + 90) < 0.15) break;
          other = (other + 1) % size;
        }
        if (other === person) continue;
        flat.push(person, other);
        if (people.heard_round[other] === null) {
          people.heard_round[other] = round;
          people.heard_from[other] = person;
        }
      }
      if (people.bought_round[person] === null && steady(person, round + 130) < 0.014) {
        people.bought_round[person] = round;
      }
    }
    people.talks.push(flat);
  }
  return people;
}
