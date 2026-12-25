# Decision Records

Why ModelCouncil works the way it does. Older records are kept as they were written. A note at the top of a record says what has changed since.

| No. | Decision | Status |
|---|---|---|
| 001 | [Web-first monorepo](ADR-001-web-first-monorepo.md) | Current |
| 002 | [One shared model service, people kept as data](ADR-002-shared-llm-agent-state.md) | Current |
| 003 | [Everybody updates at the same time in a round](ADR-003-synchronous-round-updates.md) | Current |
| 004 | [Conversations are written out after the simulation](ADR-004-post-simulation-language-rendering.md) | Changed in part by 016 |
| 005 | [Industrial look and six-chart dashboard](ADR-005-industrial-ui-analytics-dashboard.md) | Replaced by 018 |
| 006 | [Full Live runs as a background job](ADR-006-uncapped-full-live-deepseek-jobs.md) | Changed in part by 007 and 017 |
| 007 | [DeepSeek and Ollama behind one interface](ADR-007-provider-registry-and-ollama-local.md) | Changed in part by 017 |
| 008 | [Rules that react to the product](ADR-008-deterministic-product-sensitive-dynamics.md) | Changed in part by 016 |
| 009 | [Price by billing period, and more natural talk](ADR-009-pricing-and-conversation-realism.md) | Current |
| 010 | [Audit logs for every run](ADR-010-run-audit-tracing.md) | Changed in part by 016 |
| 011 | [Changing the engine's settings for one run](ADR-011-advanced-simulation-overrides.md) | Changed in part by 018 |
| 012 | [Reading product type and claims by rules](ADR-012-product-taxonomy-and-contextual-evidence.md) | Changed in part by 016 |
| 013 | [Life situation decides who needs a product](ADR-013-active-consumer-context.md) | Changed in part by 016 |
| 014 | [How strongly people influence each other](ADR-014-social-influence-calibration.md) | Current |
| 015 | [Household, work, local, school and online contacts](ADR-015-layered-social-topology-v3.md) | Current |
| 016 | [A model judges the product, and a launch is simulated](ADR-016-model-judged-products-and-launch-market.md) | Changed in part by 017 |
| 017 | [Choosing the model, local judging, what-if and price test](ADR-017-choosing-the-model-and-local-judging.md) | Current |
| 018 | [New results page, map of everybody, light and dark theme](ADR-018-results-as-a-story-and-two-themes.md) | Current |

To change a decision, add a new record with the next number, and add a note to the record it changes.
