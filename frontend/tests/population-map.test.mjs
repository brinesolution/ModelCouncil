import assert from "node:assert/strict";
import test from "node:test";

import { exampleLaunch } from "../lib/demo-population.ts";
import { buildReplay, pathTo, toldBy } from "../lib/launch-replay.ts";
import { layoutByInterest, layoutGroups } from "../lib/population-layout.ts";

const inside = (layout, width, height) =>
  layout.spots.every(
    (spot) =>
      spot.x - layout.dot >= 0 && spot.x + layout.dot <= width
      && spot.y - layout.dot >= 0 && spot.y + layout.dot <= height,
  );

test("every person gets a spot inside the map at every size and shape", () => {
  for (const [people, groups] of [[30, 5], [250, 3], [1000, 7], [5000, 31], [5000, 1]]) {
    const codes = Array.from({ length: people }, (_, i) => (i * 7) % groups);
    const labels = Array.from({ length: groups }, (_, i) => `G${i}`);
    for (const [width, height] of [[760, 480], [340, 440]]) {
      const layout = layoutGroups(codes, labels, width, height);
      assert.equal(layout.spots.filter(Boolean).length, people);
      assert.ok(inside(layout, width, height), `${people}/${groups} at ${width}`);
      assert.equal(layout.labels.reduce((sum, label) => sum + label.count, 0), people);
    }
  }
});

test("empty groups are left out and groups do not overlap", () => {
  const codes = [...Array(100).fill(0), ...Array(60).fill(2)];
  const { spots, labels } = layoutGroups(codes, ["a", "empty", "b"], 700, 400);
  assert.deepEqual(labels.map((label) => label.text), ["a", "b"]);
  const right = Math.max(...spots.slice(0, 100).map((spot) => spot.x));
  const left = Math.min(...spots.slice(100).map((spot) => spot.x));
  assert.ok(right < left);
});

test("the interest view keeps people in order and on screen", () => {
  const intents = Array.from({ length: 5000 }, (_, i) => ((i * 37) % 100) ** 2 / 20000);
  const layout = layoutByInterest(intents, 0.5, 700, 460);
  assert.ok(inside(layout, 700, 460));
  const low = layout.spots[intents.indexOf(Math.min(...intents))];
  const high = layout.spots[intents.indexOf(Math.max(...intents))];
  assert.ok(low.x < high.x);
});

test("replay follows the engine: whole rounds match and nobody passes on unheard news", () => {
  const people = exampleLaunch(300, 20);
  const replay = buildReplay(people);
  for (let round = 0; round <= 20; round += 1) {
    const shown = replay.heardAt.filter((time) => time <= round).length;
    const recorded = people.heard_round.filter((value) => value !== null && value <= round).length;
    assert.equal(shown, recorded);
    assert.equal(
      replay.boughtAt.filter((time) => time <= round).length,
      people.bought_round.filter((value) => value !== null && value <= round).length,
    );
  }
  people.heard_from.forEach((teller, person) => {
    if (teller !== null && teller >= 0) assert.ok(replay.heardAt[teller] < replay.heardAt[person]);
  });
});

test("the path to a person starts with an advert", () => {
  const people = exampleLaunch(300, 20);
  const person = people.heard_from.findLastIndex((teller) => teller !== null && teller >= 0);
  const path = pathTo(people, person);
  assert.equal(path.at(-1), person);
  assert.equal(people.heard_from[path[0]], -1);
  assert.ok(toldBy(people, path.at(-2)).includes(person));
});
