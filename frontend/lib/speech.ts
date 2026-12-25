import { steady, type LaunchReplay } from "./launch-replay.ts";
import type { PeopleData } from "../types/results";

export interface Speech {
  person: number;
  at: number;
  text: string;
}

/** Rounds a bubble stays on the map. */
export const SPEECH_ROUNDS = 1.7;
const LONGEST = 74;

export function shorten(text: string, longest = LONGEST): string {
  if (text.length <= longest) return text;
  const cut = text.slice(0, longest);
  return `${cut.slice(0, Math.max(cut.lastIndexOf(" "), longest - 14)).replace(/[,;.\s]+$/, "")}…`;
}

/**
 * Real first reactions, said when the person hears of the product. Bubbles follow each
 * other with a gap, so that only a couple are ever on screen.
 */
export function speeches(people: PeopleData, replay: LaunchReplay, gap = 0.8): Speech[] {
  const all = Object.entries(people.quotes)
    .map(([key, text]) => ({ person: Number(key), at: replay.heardAt[Number(key)], text }))
    .filter((item) => Number.isFinite(item.at) && item.text)
    .sort((left, right) => left.at - right.at || steady(left.person, 8) - steady(right.person, 8));
  const kept: Speech[] = [];
  for (const item of all) {
    const at = Math.max(item.at, 0.15);
    if (kept.length && at < kept[kept.length - 1].at + gap) continue;
    kept.push({ ...item, at, text: shorten(item.text) });
  }
  return kept;
}

export function speakingAt(list: Speech[], time: number): Speech[] {
  return list.filter((item) => item.at <= time && time < item.at + SPEECH_ROUNDS).slice(-2);
}
