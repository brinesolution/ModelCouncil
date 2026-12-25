import type { ReasonGroup, ScenarioKey } from "../types/results";

/** Words for the engine's keys, shared by every page that shows them. */
export const SCENARIOS: Record<ScenarioKey, string> = {
  no_talk: "If nobody talked about it",
  more_talk: "If people talked much more",
  fewer_adverts: "With half the adverts",
  more_adverts: "If adverts reached another 25% of people",
  no_reviews: "Without buyer reviews",
  cheaper: "At a price 20% lower",
  dearer: "At a price 25% higher",
};

const DRIVERS: Record<string, [string, string]> = {
  need: ["They need it", "They do not need it"],
  price: ["The price feels right", "The price puts them off"],
  usefulness: ["It looks useful", "It does not look useful"],
  quality: ["They trust the quality", "They doubt the quality"],
  trust: ["They believe the seller", "They do not believe the claims"],
  novelty: ["It feels new", "Nothing new in it"],
  privacy: ["Privacy is a plus", "Privacy worries them"],
};

export function reasonLabel(reason: Pick<ReasonGroup, "driver" | "leaning">): string {
  const labels = DRIVERS[reason.driver];
  return labels ? labels[reason.leaning === "for" ? 0 : 1] : reason.driver;
}

const PEOPLE_WHO: Record<string, string> = {
  Student: "students",
  Working: "people who work",
  Homemaker: "homemakers",
  "Looking for work": "people looking for work",
  Retired: "retired people",
  "Baby or toddler (0-2)": "parents of a baby or toddler",
  "Child (3-11)": "parents of a child (3-11)",
  "Teenager (12-17)": "parents of a teenager",
  "Grown-up children": "parents of grown-up children",
  "No children": "people without children",
  "Lowest third": "people with a low budget",
  "Middle third": "people with a middle budget",
  "Highest third": "people with a high budget",
  "Big city": "people in big cities",
  "Mid-size city": "people in mid-size cities",
  "Small town": "people in small towns",
};

/** A group as it would be named in a sentence. */
export function groupInWords(dimension: string, label: string): string {
  if (dimension === "Age") return `people aged ${label}`;
  return PEOPLE_WHO[label] ?? `${dimension.toLowerCase()}: ${label.toLowerCase()}`;
}

export const DIALOGUE: Record<string, string> = {
  economy: "The main ones",
  balanced: "The main ones",
  full: "The main ones",
  full_live: "Every one",
};
export const TIMING: Record<string, string> = { steady: "Spread evenly", burst: "Big start", build: "Slow build-up" };
export const BILLING: Record<string, string> = { one_time: "", monthly: " a month", yearly: " a year" };
