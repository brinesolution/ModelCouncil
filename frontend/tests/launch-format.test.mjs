import assert from "node:assert/strict";
import test from "node:test";

import {
  MAX_SEED,
  axisTop,
  randomSeed,
  rangeText,
  rupees,
  sharePercent,
  simulatedTime,
} from "../lib/launch-format.ts";

test("random seeds stay inside the range the API accepts", () => {
  assert.equal(randomSeed(() => 0), 0);
  assert.equal(randomSeed(() => 0.9999999999999999), MAX_SEED);
  const seeds = new Set(Array.from({ length: 50 }, () => randomSeed()));
  assert.ok(seeds.size > 45);
});

test("small shares keep a decimal so they stay distinguishable", () => {
  assert.equal(sharePercent(0.012), "1.2%");
  assert.equal(sharePercent(0.006), "0.6%");
  assert.equal(sharePercent(0), "0%");
  assert.equal(sharePercent(0.934), "93%");
  assert.equal(sharePercent(1.4), "100%");
  assert.equal(rangeText({ low: 0.02, high: 0.11 }), "2.0% to 11%");
});

test("replay time switches unit as it grows", () => {
  assert.equal(simulatedTime(5), "5 simulated minutes");
  assert.equal(simulatedTime(600), "10 simulated hours");
  assert.equal(simulatedTime(129600), "Day 90");
});

test("axis top always holds the data", () => {
  assert.equal(axisTop(0), 0.02);
  assert.equal(axisTop(0.051), 0.1);
  assert.equal(axisTop(0.97), 1);
  assert.equal(rupees(3605.82), "₹3,606");
});
