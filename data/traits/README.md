# Trait Data Contract

ModelCouncil exposes editable Excel workbooks as the human-readable trait interface. During Phase 2A, `catalog.source.json` is the reproducible generator source and every category is required to contain exactly 10 trait rows. Python reads workbook data only through `ExcelTraitRepository`; behavioural code never depends on workbook cell coordinates.

## Current workbook set

```text
data/traits/
├── demographics.xlsx
├── occupations.xlsx
├── personality.xlsx
├── emotions.xlsx
├── economic_traits.xlsx
├── consumer_behaviour.xlsx
├── social_behaviour.xlsx
├── technology.xlsx
├── decision_styles.xlsx
├── archetypes.xlsx
└── compatibility_rules.xlsx
```

Additional workbooks such as `education.xlsx`, `interests.xlsx`, `lifestyle.xlsx`, `relationships.xlsx`, and market-calibration datasets can be introduced later without changing the loader contract.

## Required sheets

### `Traits`

Every workbook uses named columns. These columns are mandatory:

| column | meaning |
|---|---|
| `key` | stable machine identifier; do not casually rename after use |
| `weight` | positive sampling weight; the loader normalizes enabled rows |
| `enabled` | whether the row participates in generation |

`label` is strongly recommended for human-readable text.

Any additional columns are category-specific attributes and are preserved by the loader in `TraitValue.attributes`. Examples include `logicality`, `income_min`, `technology_adoption`, `message_accuracy`, and `evidence_requirement`.

Phase 2J-B adds an explicit activation contract in `simulation/population/activation.py`. Every loaded attribute is classified as **active**, **derived**, or **provenance-only**. Loading a column no longer implies that the numerical consumer uses it. Tests fail when a newly loaded attribute has no activation declaration.

### `Metadata`

The metadata sheet uses `field` / `value` columns and currently records:

- `schema_version` — Phase 1 workbooks use `1.0`;
- `category` — stable category key;
- `workbook` / purpose notes where present;
- editing and weight-normalization guidance.

If `category` is absent, the loader falls back to the workbook filename stem.

## Current category intent

Age, work, children, income and spending are not taken from these workbooks alone. They are planned together first, using `data/calibration/india_population_2026.json`, and the traits are then sampled to fit each person. Without that file the workbooks decide everything.

- `demographics` — age-band/household/urbanity starting profiles;
- `occupations` — occupation priors with minimum age, income range, and technology exposure;
- `personality` — logicality, emotionality, stubbornness, risk, curiosity, sociability;
- `emotions` — optimism, fear, excitement, FOMO, status, security, reactance;
- `economic_traits` — price/discount sensitivity, savings, luxury, value, spending;
- `consumer_behaviour` — brand loyalty, switching, research, quality, convenience, review trust;
- `social_behaviour` — sociability, peer/family influence, social proof, persuasion, message accuracy;
- `technology` — digital adoption, AI familiarity/trust, privacy concern, early adoption;
- `decision_styles` — logic/emotion/social/price decision weights and evidence requirements;
- `archetypes` — optional high-level priors that reference other stable category keys;
- `compatibility_rules` — declarative starting constraints/correlations such as student income caps.

## Loader behavior

`simulation/population/excel_repository.py`:

1. discovers `*.xlsx` files;
2. reads the `Traits` sheet;
3. ignores disabled or non-positive-weight rows;
4. normalizes remaining weights into probabilities;
5. keeps stable key/label values;
6. preserves category-specific columns as attributes;
7. reads optional `Metadata`;
8. validates the complete catalog before use.

The Excel-backed generator now samples demographics, archetypes, occupations, personality, economics, social behaviour, technology, consumer behaviour, decision style, and emotion. Archetype preferences are soft probability multipliers rather than fixed personas. Compatibility rules are parsed and applied deterministically after profile construction, and each applied rule is written into the run audit trace.

Age is generated from the intersection of the sampled demographic age range and occupation minimum age; the previous fixed maximum near 55 is no longer used. The current demographic catalog therefore produces consumers into their 60s.

The generated population can still use the bootstrap distributions when no Excel repository is supplied. Bootstrap/manual agents receive neutral default `ConsumerContext` values and retain the legacy category-affinity need fallback; rich category/life-context need is used when active Excel context is present. This keeps tests and development independent from external files while preventing placeholder context from being treated as real demographics.

## Rules

1. Every current trait category must contain exactly **10** rows with unique stable keys.
2. Behavioral intensities normally use `0..1`; product opinions use `-1..1`.
3. Sampling weights do not need to sum to one.
4. Stable `key` values are machine contracts; labels/descriptions may be edited more freely.
5. Avoid deterministic stereotypes: profiles are priors plus correlated random variation.
6. Impossible combinations belong in compatibility/correlation rules rather than scattered conditional logic.
7. Explicit model assumptions must remain inspectable and versioned.
8. Simulation output must stay labeled synthetic until real-world calibration is performed.
9. Future empirical datasets may calibrate these distributions without changing the `ConsumerAgent` interface.
10. `ConsumerAgent.context` is the active nested home for demographic, occupation, economic, decision, emotional, behavioural, technology, and social context; do not flatten new workbook columns into `AgentTraits` without an explicit modeling reason.
11. Category/life-context need is product-form specific. Generic `product_need` is only a modest prior for Excel-backed agents rather than a universal appetite for unrelated products.
12. Compatibility-rule grammar is validated; unsupported conditions, targets, operators, or effects must fail rather than being silently ignored.
