# ADR-016: Model-Judged Products and a Launch Market

**Date:** 2026-12-24
**Status:** Accepted, implemented locally
**Changes:** ADR-004 and ADR-008, in the points listed below
**Changed by:** ADR-017, on choosing the model and judging with a local one

## Context

Tests with custom products showed that results barely depended on the product:

- A good kitchen product, a bad one ("smells of burning plastic") and a neutral one-line pitch all scored 42.1% purchase intent. A pitch stuffed with keywords scored 65.5%.
- For baby formula, singles scored higher than parents.
- 100 rounds of conversation moved average intent from 26.6% to 26.7%.
- None of 5,398 template dialogue lines mentioned anything from the pitch.

Keyword rules cannot tell what a pitch means, and a population that already knows the product has little left to learn from talking.

## Decision

1. **A language model may set each consumer's starting point.** One call reads the product: its strengths, risks, a typical price and the claims people would repeat. Batched calls then give each consumer's need, beliefs, chance of buying, main reason and a quote. This replaces the rule in ADR-008 that no model changes numerical state.
2. **The rounds stay in Python.** The model is not called inside a round. Conversations, belief updates, purchases and reviews follow seeded rules. Writing out conversations still never changes a number, as ADR-004 requires.
3. **The launch is simulated.** People start unaware. They hear about the product from adverts or each other, repeat specific claims, buy, and leave reviews. Rounds divide a launch window measured in days.
4. **The population is planned before traits are sampled.** Age, work, children, income and spending are drawn together, using the figures in `data/calibration/india_population_2026.json`.
5. **Results show a range.** Extra runs with other seeds and varied model answers give a 5% to 95% range. Consumer groups and reasons are reported beside it.

## Repeating a run

Model answers are saved in `data/generated/evaluations`, keyed by product, model, population, seed and prompt version. The same seed repeats a run exactly while those files exist. A new seed asks the model again. The web form uses a new seed for each run unless the user enters one.

## When no model is available

The run continues on the ADR-008 rules, and the response and results page say so. `MODEL_COUNCIL_EVALUATION_MODE=rules` selects this on purpose. `SimulationEngine.run` without `evaluation` and `market` gives the same output as before this change.

## Safety

The pitch reaches the model as data, with an instruction not to follow anything inside it. Replies are parsed into bounded numbers. Rows with missing values are dropped, and a batch that repeats one filler answer is rejected. Provider error text is not shown to the user.

## Limits

- The percentages are not calibrated against sales or survey data. Changing the panel prompt moved one product from 15.5% to 10.6%. Comparing products under one setup is safer than reading a single number.
- Advertising reach, review rate, social proof and satisfaction weights are assumptions (`MarketConfig`).
- Which age groups work, study or have children is partly assumed. The calibration file marks each figure as official or assumed.
- With more than `MODEL_COUNCIL_PANEL_SIZE` people, the rest take the answer of a similar person who was asked.
- Ranges cover chance inside the simulation. They do not cover how wrong the model may be about the real market.
- Local models needed their own form and a correction. ADR-017 has the measurements.
