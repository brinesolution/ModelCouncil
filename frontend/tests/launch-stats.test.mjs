import assert from "node:assert/strict";
import test from "node:test";

import { exampleLaunch } from "../lib/demo-population.ts";
import {
  bestBy, certainty, compareRuns, concentration, crossTable, mindsChanged, newsByRound, peopleRows, priceMoney,
  stepsFromAdvert, strongestCell, toCsv, topSpreaders,
} from "../lib/launch-stats.ts";
import { buildReplay } from "../lib/launch-replay.ts";
import { layoutBySteps } from "../lib/population-layout.ts";
import { SPEECH_ROUNDS, shorten, speakingAt, speeches } from "../lib/speech.ts";

const near = (left, right, gap = 1e-9) => assert.ok(Math.abs(left - right) < gap, `${left} is not ${right}`);

test("two traits split everybody once and average inside each cell", () => {
  const people = exampleLaunch(200, 10);
  people.intents = people.ids.map((id) => (id % 2 ? 0.4 : 0.1));
  const rows = { name: "A", labels: ["even", "odd"], codes: people.ids.map((id) => id % 2) };
  const columns = { name: "B", labels: ["x", "y", "nobody"], codes: people.ids.map((id) => (id < 100 ? 0 : 1)) };
  const cells = crossTable(people, rows, columns);
  assert.equal(cells.flat().reduce((sum, cell) => sum + cell.size, 0), 200);
  near(cells[1][0].intent, 0.4);
  assert.equal(cells[0][2].size, 0);
  assert.equal(strongestCell(cells).row, 1);
});

test("changed minds count only people who heard, and every one of them", () => {
  const people = exampleLaunch(300, 12);
  assert.equal(mindsChanged(people), null);
  people.first_intents = people.ids.map(() => 0.1);
  people.intents = people.ids.map((id) => 0.1 + (id % 3 - 1) * 0.05);
  const heard = people.heard_round.filter((round) => round !== null).length;
  const result = mindsChanged(people);
  assert.equal(result.warmer + result.same + result.cooler, heard);
  assert.equal(result.bands.reduce((sum, band) => sum + band.people, 0), heard);
  assert.equal(result.bands.length % 2, 1);
});

test("concentration runs from nobody to everybody and knows an even crowd", () => {
  const even = concentration(Array(100).fill(0.2));
  near(even.topFifth, 0.2, 1e-6);
  near(even.curve[0], 0);
  near(even.curve[20], 1, 1e-6);
  const steep = concentration([...Array(90).fill(0), ...Array(10).fill(0.5)]);
  near(steep.topFifth, 1, 1e-6);
  near(steep.halfFrom, 0.05);
  assert.equal(concentration(Array(100).fill(0)), null);
});

test("steps, news and spreaders agree with who told whom", () => {
  const people = exampleLaunch(300, 15);
  const steps = stepsFromAdvert(people);
  steps.forEach((step, person) => {
    if (people.heard_round[person] === null) assert.equal(step, null);
    else if (people.heard_from[person] < 0) assert.equal(step, 0);
    else assert.equal(step, steps[people.heard_from[person]] + 1);
  });
  const news = newsByRound(people, 15);
  const heard = people.heard_round.filter((round) => round !== null).length;
  assert.equal(news.reduce((sum, item) => sum + item.adverts + item.people, 0), heard);
  const [first] = topSpreaders(people, 3);
  assert.ok(first.reached >= first.told && first.told > 0);
});

test("rings keep everybody on the map, further out with every step", () => {
  for (const size of [40, 420, 5000]) {
    const people = exampleLaunch(size, 14);
    const steps = stepsFromAdvert(people);
    for (const [width, height] of [[760, 480], [340, 440]]) {
      const layout = layoutBySteps(steps, width, height);
      assert.equal(layout.spots.filter(Boolean).length, size);
      assert.ok(layout.spots.every((spot) => spot.x >= 0 && spot.x <= width && spot.y >= 0 && spot.y <= height), `${size} at ${width}`);
      assert.equal(layout.labels.reduce((sum, label) => sum + label.count, 0), size);
    }
  }
  const nobody = layoutBySteps(Array(50).fill(null), 700, 400);
  assert.equal(nobody.spots.filter(Boolean).length, 50);
});

test("price tables turn an index into buyers, revenue and profit", () => {
  const point = (price, index) => ({ price, index, index_low: index * 0.9, index_high: index * 1.1, best_share: 0, intent: 0, revenue_per_1000: 0, current: index === 1 });
  const rows = priceMoney([point(80, 1.5), point(100, 1), point(130, 0.9)], { low: 0.04, middle: 0.05, high: 0.06 }, 70);
  near(rows[1].buyersLow, 36);
  near(rows[1].buyersHigh, 66);
  near(rows[1].buyers, 50);
  near(rows[1].revenue, 5000);
  near(rows[0].profit, 750);
  assert.equal(bestBy(rows, "profit").price, 130);
  assert.equal(bestBy(rows, "revenue").price, 80);
});

test("a change counts only when its whole range is on one side", () => {
  const scenario = (low, high) => ({ change_low: low, change_high: high });
  assert.equal(certainty(scenario(0.01, 0.03)), "better");
  assert.equal(certainty(scenario(-0.03, -0.01)), "worse");
  assert.equal(certainty(scenario(-0.01, 0.02)), "unclear");
});

test("a run leads only when its range is clear of the others", () => {
  const run = (name, value, range) => ({ name, value, range });
  assert.equal(compareRuns([run("a", 0.1, null)]), null);
  assert.equal(compareRuns([run("a", 0.1, [0.08, 0.12]), run("b", 0.05, [0.04, 0.07])]).clear, true);
  assert.equal(compareRuns([run("a", 0.1, [0.06, 0.12]), run("b", 0.05, [0.04, 0.07])]).clear, false);
  assert.equal(compareRuns([run("a", 0.1, null), run("b", 0.05, null)]).clear, false);
});

test("the export has one row for each person and cannot run as a formula", () => {
  const people = exampleLaunch(50, 5);
  people.quotes = { 3: '=HYPERLINK("http://x","hi"), really' };
  const rows = peopleRows({}, people, (round) => round * 2);
  assert.equal(rows.length, 51);
  assert.ok(rows.every((row) => row.length === rows[0].length));
  const text = toCsv(rows);
  assert.ok(text.includes(`"'=HYPERLINK(""http://x"",""hi""), really"`));
  assert.equal(toCsv([["-5", -5, null, true]]), "'-5,-5,,true");
});

test("speech bubbles are real quotes, after the person has heard, a few at a time", () => {
  const people = exampleLaunch(300, 20);
  people.quotes = Object.fromEntries(people.ids.map((id) => [id, `Quote number ${id}`]));
  const replay = buildReplay(people);
  const list = speeches(people, replay);
  assert.ok(list.length > 5);
  for (const item of list) assert.ok(item.at >= replay.heardAt[item.person]);
  for (let time = 0; time < 20; time += 0.3) {
    const now = speakingAt(list, time);
    assert.ok(now.length <= 2);
    assert.ok(now.every((item) => time - item.at < SPEECH_ROUNDS));
  }
  assert.ok(shorten("word ".repeat(40)).length <= 75);
});
