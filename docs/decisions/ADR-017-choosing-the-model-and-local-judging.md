# ADR-017: Choosing the Model, Judging Locally and Showing What Would Change

**Date:** 2026-12-25
**Status:** Accepted, implemented locally
**Changes:** ADR-016, in the points listed below

## Context

ADR-016 let a language model judge the product, but the choice of model was hidden in `.env`. A run whose model failed continued on keyword rules, which give very different numbers. Local models were slow, too hopeful about buying and unreliable in JSON. The results showed one outcome with no way to ask what would change it.

## Decision

1. **The person picks who answers.** `model_source` is `deepseek`, `ollama`, `rules` or `auto`, and `model_id` names a local model. A run that was asked to use a model stops with a reason when that model fails. Only `auto` may continue on rules, and the results page says so.
2. **A run can be followed and stopped.** The client sends a `run_id`, polls the progress and can cancel. Cancelling closes the connection to the model, which also stops a local one.
3. **Local models use their own form.** See the next section.
4. **More of the launch can be set.** The audience, a main rival, the timing of adverts and the amount of talk are part of the request. Monthly products can be cancelled after buying.
5. **What-if launches use the same luck.** Each one replays the launch for the same people with the same random draws and one change, so the difference comes from the change and not from chance.
6. **A price test asks the same people again.** Likely buyers name a chance at five prices. Only the relative change is used, so the level stays that of the main run.

## Judging with a local model

Small models differ from DeepSeek in ways that can be measured, so they get a different form:

- They write short text lines instead of JSON. That is much shorter and drops far fewer people.
- They name the usual price of such a product before they see the seller's price. Shown ₹2,499 first, `qwen3:8b` calls ₹2,200 normal for a kettle; otherwise it says ₹1,500.
- They read the product first. Its scores and the faults it admits are repeated beside the people, because small models lose sight of the product's quality while they compare people.
- They are not asked about price. The simulation's own price formula works it out from each person's money and the price of similar products. It follows DeepSeek's price opinions better than granite4's own answers do.
- They give the words before the chance of buying. The reason comes last, because a missing reason can be worked out.
- People outside a product's child ages cannot score high for it.
- Their chance of buying is corrected with a line in log-odds, one per model family (`LOCAL_LEVEL`).
- Their trust in the seller is scaled down in the same way (`LOCAL_TRUST`). For the good kettle `qwen3:8b` gave 0.77 where DeepSeek gave 0.18.
- A quote such as "too expensive" or "can't afford" overrides the price formula for that person.
- A model that thinks out loud even with thinking turned off, such as `qwen3:4b`, has the first words of its answers written for it. The provider notices this on the first question.
- Written conversations use one short sentence per turn.

Average chance of buying for the same 16 people, on an 8 GB laptop GPU:

| Product | DeepSeek | `qwen3:8b` | `qwen3:4b` | `granite4:7b-a1b-h` |
|---|---|---|---|---|
| Kettle with warranty, ₹899 | 9.4% | 10.1% | 9.7% | 4.5% |
| Kettle that smells of burning, ₹2,499 | 1.6% | 1.3% | 3.6% | 3.0% |
| Infant formula, ₹650 | 1.4% | 2.7% | 1.0% | 2.0% |
| Watch, ₹2,40,000 | 0.3% | 0.5% | 1.6% | 0.4% |
| Mobile recharge, ₹199 | 14.3% | 6.7% | 8.5% | 6.3% |
| Heated lunchbox, ₹1,499 | 8.9% | 5.5% | 12.9% | failed |
| Budget app, ₹399 a month | 5.9% | 9.0% | 10.3% | 7.9% |
| Agreement person by person (correlation) | | 0.76 | 0.71 | 0.66 |
| Seconds for 8 people | | 9 to 11 | 6 | 4 to 6 |

The correction was fitted on these same products. Fitted on six and applied to the seventh, `qwen3:8b` stayed within about a factor of two on five of them, and gave less than half of DeepSeek's figure for the recharge and twice it for the budget app. After the failed lunchbox reading, a third attempt with more freedom was added.

`ministral-3` (3b and 8b) was tried and dropped: it often failed on one product, and the 8b version did not fit on the GPU.

## Limits

- The correction makes local models agree with DeepSeek. It does not make either of them agree with real sales.
- It was measured on seven products. A very different product may be further off.
- Price sensitivity comes from what simulated people say. In real surveys people tend to sound more price-sensitive than they are.
- Local models rarely voice a doubt about a product that most people like, so doubts spread less than with DeepSeek.
- What-if results cover the changes listed on the page, one at a time. Two changes together need a new run.
- An audience changes who is simulated. The page shows about how much of the adult population it covers.
