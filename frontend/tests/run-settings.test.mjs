import assert from "node:assert/strict";
import test from "node:test";

import {
  addMeasured, durationText, firstChoice, measuredFor, modelNote, outOfCredit, readChoice, readMeasured, settleChoice, whoAnswered,
} from "../lib/model-choice.ts";
import {
  audienceOf, buildRequest, defaultSettings, findProblem, peopleIn, readDraft, readPrice, runStages,
} from "../lib/run-settings.ts";

const model = (id, recommended = false) => ({
  id, label: id, size_bytes: 5.2e9, parameter_size: "8.2B", quantization: "Q4", recommended,
});
const provider = (id, extra = {}) => ({
  id, label: id, kind: id === "ollama" ? "local" : "cloud", available: true, reachable: true,
  status_message: "", credit_usd: null, models: [model("small"), model("best", true)], ...extra,
});
const catalog = (deepseek = {}, ollama = {}) => ({
  providers: [provider("deepseek", deepseek), provider("ollama", ollama)],
});

test("the first choice is online, then local, then fixed rules", () => {
  assert.deepEqual(firstChoice(catalog()), { source: "deepseek", modelId: "best" });
  assert.deepEqual(firstChoice(catalog({ credit_usd: 0.01 })), { source: "ollama", modelId: "best" });
  assert.deepEqual(firstChoice(catalog({ available: false }, { models: [] })), { source: "rules", modelId: null });
  const added = (ollama) => ({ providers: [provider("deepseek", { credit_usd: 0 }), provider("ollama", ollama), provider("gemini")] });
  assert.equal(firstChoice(added({})).source, "ollama");
  assert.equal(firstChoice(added({ available: false })).source, "gemini");
  assert.deepEqual(readChoice('{"source":"custom","modelId":"best"}'), { source: "custom", modelId: "best" });
  assert.equal(outOfCredit(provider("deepseek", { credit_usd: 0 })), true);
  assert.equal(outOfCredit(provider("deepseek")), false);
});

test("a remembered model is kept while it is installed", () => {
  assert.deepEqual(settleChoice(catalog(), { source: "ollama", modelId: "small" }), { source: "ollama", modelId: "small" });
  assert.deepEqual(settleChoice(catalog(), { source: "ollama", modelId: "gone" }), { source: "ollama", modelId: "best" });
  assert.deepEqual(settleChoice(catalog({}, { available: false }), { source: "ollama", modelId: "small" }), { source: "deepseek", modelId: "best" });
  assert.deepEqual(settleChoice(catalog(), { source: "rules", modelId: null }), { source: "rules", modelId: null });
  assert.equal(readChoice("{broken"), null);
  assert.equal(readChoice('{"source":"other"}'), null);
});

test("run times are remembered per model and size", () => {
  const choice = { source: "ollama", modelId: "best" };
  let runs = addMeasured([], { ...choice, people: 1000, seconds: 60 });
  runs = addMeasured(runs, { ...choice, people: 1000, seconds: 50 });
  assert.equal(runs.length, 1);
  assert.equal(measuredFor(runs, choice, 900).seconds, 50);
  assert.equal(measuredFor(runs, choice, 5000), null);
  assert.equal(measuredFor(runs, { source: "deepseek", modelId: "best" }, 1000), null);
  assert.deepEqual(readMeasured("nope"), []);
  assert.equal(durationText(18.4), "18 s");
  assert.equal(durationText(150), "2.5 min");
  assert.equal(durationText(120), "2 min");
});

test("results say who answered", () => {
  assert.equal(whoAnswered("rules", null, null), "Fixed rules, no AI");
  assert.equal(whoAnswered("llm", "ollama", "qwen3:8b"), "qwen3:8b on this computer");
  assert.equal(whoAnswered("llm", "deepseek", "deepseek-v4-flash"), "DeepSeek (deepseek-v4-flash)");
  assert.equal(whoAnswered("llm", "gemini", "gemini-3.5-flash-lite"), "Google Gemini (gemini-3.5-flash-lite)");
});

test("default settings are ready to run and ask everybody", () => {
  const settings = defaultSettings();
  assert.equal(findProblem(settings), null);
  assert.equal(audienceOf(settings), null);
  assert.equal(peopleIn(settings), 1000);
  const request = buildRequest(settings, { source: "deepseek", modelId: "m" }, 7, "run-12345678");
  assert.equal(request.seed, 7);
  assert.equal(request.advanced_config, null);
  assert.equal(request.respondents, null);
  assert.equal(request.rival, null);
  assert.equal(request.price_test, true);
});

test("fixed rules leave out what only a model can do", () => {
  const settings = { ...defaultSettings(), priceTest: true, rivalName: "Other", respondents: "100", dialogue: "full" };
  const request = buildRequest(settings, { source: "rules", modelId: null }, 7, null);
  assert.equal(request.price_test, false);
  assert.equal(request.rival, null);
  assert.equal(request.respondents, null);
  assert.equal(request.dialogue_mode, "economy");
  assert.deepEqual(runStages(false, true).map((stage) => stage.key), ["people", "simulating", "repeating"]);
  assert.equal(runStages(true, false).some((stage) => stage.key === "pricing"), false);
});

test("problems name the field they belong to", () => {
  const field = (change) => findProblem({ ...defaultSettings(), ...change })?.field;
  assert.equal(field({ name: " " }), "name");
  assert.equal(field({ pitch: "short" }), "pitch");
  assert.equal(field({ price: "abc" }), "price");
  assert.equal(field({ ageMin: 40, ageMax: 30 }), "ageMax");
  assert.equal(field({ launchDays: 3 }), "launchDays");
  assert.equal(field({ rivalPrice: "500" }), "rivalName");
  assert.equal(field({ respondents: "5" }), "respondents");
  assert.equal(field({ seed: "1.5" }), "seed");
  assert.equal(field({ population: "large", rounds: 40 }), "rounds");
  assert.equal(field({ fineTuning: true, rounds: 40, advanced: { ...defaultSettings().advanced, baseK: 0 } }), "advanced");
  assert.equal(readPrice("4,999"), 4999);
  assert.equal(readPrice(""), null);
});

test("a kept draft survives missing and damaged fields", () => {
  const draft = readDraft(JSON.stringify({ name: "Mine", rounds: "many", work: ["worker"], advanced: { baseK: 9 } }));
  assert.equal(draft.name, "Mine");
  assert.equal(draft.rounds, 20);
  assert.deepEqual(draft.work, ["worker"]);
  assert.equal(draft.advanced.baseK, 9);
  assert.equal(draft.advanced.populationSize, 1000);
  assert.deepEqual(readDraft("{oops"), defaultSettings());
});

test("only compared models carry a note", () => {
  assert.equal(modelNote("qwen3:8b"), "Closest to DeepSeek");
  assert.match(modelNote("granite4:7b-a1b-h"), /^Fastest/);
  assert.equal(modelNote("llama3:8b"), null);
});
