# Simulation Round Specification

## Time

The rounds divide the launch window evenly. With the defaults, 20 rounds over 90 days are 4.5 days each.

`simulated_minutes_per_round` applies only when the engine runs without a launch window. The website and the API always simulate one.

## Before the first round

1. Plan and sample the population.
2. Judge the product with a model, or with the built-in rules. This sets each person's starting beliefs and chance of buying.
3. Build the social network.
4. Make a few people aware of the product. Everybody else starts unaware.

## Inputs

At the start of round `t` the engine has:

- immutable/frozen snapshot of all agent states `S(t)`;
- candidate social graph;
- product knowledge;
- active global events;
- experiment configuration;
- seed/random generator state.

## Round sequence

```text
1. Show adverts, which make some people aware
2. Freeze S(t)
3. Schedule conversations: only people who know the product can start one
4. Generate the seeded interaction for each pair
5. Give each turn a specific point from the pitch, or a doubt
6. Collect evidence by listener and topic
7. Add evidence from reviews for people who read them
8. Measure how many of each person's contacts have bought
9. Aggregate all evidence synchronously
10. Update beliefs, confidence and knowledge
11. Derive opinion and purchase intent, and commit S(t+1)
12. Make people aware who heard about the product in a conversation
13. Decide who buys, how satisfied they are and whether they leave a review
14. Decide who cancels, for products charged by the month
15. Record the round

After the last round:

16. Score conversation importance
17. Write out conversations through the chosen model, within the limit for the dialogue mode
18. Keep the built-in wording when a written one fails its check
19. Work out ranges, groups, reasons, the price test and the what-if launches
```

Steps 1, 5, 7, 8 and 12 to 14 belong to the launch market in `simulation/market/dynamics.py`. They are skipped when the engine runs without it.

## Persistent layered network versus active interaction

Before round 1, the population already has persistent synthetic household, workplace, locality, education, and online-interest memberships. The graph builder uses those explicit layers first, then uses affinity K-neighbour search to fill remaining heterogeneous target degree, followed by bounded triadic closure and structured weak bridges.

`K` therefore controls affinity candidate/fill scale. It never implies exactly `K` friends and never implies `K` conversations per round.

Current normal conversation capacity is two per agent per round.

## Pair selection

Before neighbour selection, the scheduler chooses a seeded weighted subset of potential initiators. The initialization default is 20% of the population per round, weighted by sociability and product salience. Other agents can still participate as recipients.

For an initiator, candidate neighbour scores are influenced by:

- similarity;
- relationship strength;
- social-layer interaction opportunity;
- product salience;
- sociability;
- later topic relevance/activity/event context;
- cooldown;
- small seeded random jitter.

Neighbour selection is probabilistic/weighted, not always nearest-neighbour-first. Household/workplace/local/education/online context can therefore change contact probability even when two candidate edges have similar numerical trait similarity.

## Synchronous state rule

All interactions read the same `S(t)` state. No conversation should permanently mutate another agent before the round aggregation stage.

This prevents code iteration order from acting like an invisible social rule.

The implemented aggregator is pure: it returns `RoundAggregation(belief_updates, confidence_delta)` without mutating the input agent. `SimulationEngine` converts this into `AgentStateDelta` values and commits them only after every conversation in the round has been evaluated from the frozen snapshot.

## Topic evidence

Each listener receives evidence per topic.

Example:

```text
price:
  stance = -0.40
  argument_strength = 0.65
  trust = 0.70
  relationship = 0.55
  similarity = 0.80
  speaker_confidence = 0.60
  speaker_knowledge = 0.50
  novelty = 1.00
```

## Credibility and receptivity

Initial credibility combines source trust, relationship, speaker confidence/knowledge, and similarity.

Listener receptivity depends primarily on stubbornness and confidence in the initialization model.

These coefficients are model assumptions and should eventually be configuration/versioned parameters.

## Bounded confidence

Incoming stances far outside the listener's acceptance range receive little influence rather than being averaged blindly.

Reactance/backfire is not part of the first implementation.

## Saturation

Total social pressure uses a saturating function so influence has diminishing returns as more evidence arrives.

Repeated arguments should later split into two mechanisms:

- argument novelty decreases;
- social proof may still increase.

## Conflicting evidence

If credible neighbours disagree strongly, the listener may:

- move only slightly;
- lose confidence;
- remain undecided;
- change one topic belief without changing purchase intent.

## State ranges

```text
belief/opinion: -1 .. +1
confidence:      0 .. 1
knowledge:       0 .. 1
salience:        0 .. 1
purchase intent: 0 .. 1
traits:          0 .. 1 unless explicitly categorical
```

Every commit must clamp/validate legal ranges.

## Relationship evolution

After a selected conversation has produced its evidence, relationship strength and directional trust can evolve slowly for future rounds. Persistent V3 layers impose bounded relationship floors so a structural household/workplace tie does not become equivalent to a random weak acquaintance after a small number of disagreements. This does not force opinion agreement and does not change the frozen-state rule for the current round.

## Purchase intent and buying

Purchase intent is recomputed after belief/opinion changes. It is not directly copied from a conversation's sentiment.

It means the chance of buying within 90 days of hearing about the product. Each round carries the part of that chance that its days cover, so a longer launch window sells more. Only people who know the product can buy.

## Conversation transcript

A visible transcript and the semantic state effect are related but separate records.

An LLM-generated transcript is not authoritative state. In Phase 2, domain influence rules run first from deterministic semantic messages; optional language rendering occurs only after the numerical simulation has completed. See [ADR-004](../decisions/ADR-004-post-simulation-language-rendering.md).

## Failure behavior

If language generation fails:

1. retry only when a bounded retry policy exists;
2. otherwise use mathematical/background interaction;
3. record that fallback occurred;
4. do not fail the full simulation merely because one conversation failed.

This is about writing conversations out. When the model that judges the product fails, a run that asked for that model stops instead. See [ADR-017](../decisions/ADR-017-choosing-the-model-and-local-judging.md).

## Debug ledger

With `MODEL_COUNCIL_AUDIT_LEVEL=full` the audit log preserves:

```text
agent id
round
before state
incoming evidence
weights
bounded-confidence factors
aggregate targets
state delta
after state
```

This is essential for diagnosing emergent behaviour.
