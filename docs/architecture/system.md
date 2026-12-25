# System Architecture

## Purpose

ModelCouncil is web-first at the product boundary but domain-first internally. The browser is the control and visualization surface; FastAPI is the server/application boundary; `simulation/` is the authoritative agent-based simulation engine.

## Runtime topology

```text
Browser
  |
  v
Next.js frontend :3000
  |
  | JSON, with polling for progress
  v
FastAPI backend :8011
  |
  +--> Simulation engine
  |      +--> population + persistent social memberships
  |      +--> product evaluation (model or rules)
  |      +--> layered/multiplex social graph
  |      +--> conversation scheduler
  |      +--> opinion dynamics
  |      +--> purchase model
  |      +--> launch market (awareness, purchases, reviews)
  |      `--> analytics
  |
  +--> Shared LLM provider
  |      +--> DeepSeek (cloud)
  |      +--> Ollama (local)
  |      `--> Mock (tests)
  |
  `--> Persistence later
         `--> PostgreSQL/Supabase
```

## Boundaries

### Frontend

Owns user interaction and visualization only. It may display agent state but must never independently calculate authoritative social/opinion transitions.

### Backend

Owns HTTP validation, orchestration, authorization/persistence later, secret access, LLM-provider construction, and serialization.

### Simulation

Owns all domain rules. It does not import web frameworks. Tests must be able to instantiate and run simulation components directly.

### Data

Excel trait workbooks are editable input/configuration. They are loaded through an explicit repository layer so spreadsheet layout is not coupled to behavioural code.

`data/calibration/india_population_2026.json` holds the figures for age, work, children, income and spending, with the source of each and whether it is official or assumed. The population layer plans these together before it samples traits.

After individual traits are sampled, the population layer performs a deterministic second pass that assigns abstract synthetic region/city/locality structure plus household, workplace, education, and online-interest memberships. These relational memberships are generated from the population as a whole and are intentionally separate from active product state.

## Secret flow

```text
root .env
  -> backend settings
  -> DeepSeekProvider
```

No DeepSeek secret enters `NEXT_PUBLIC_*` or browser source.

## Product input evolution

Current:

```text
text pitch -> normalized HTTP request -> Product domain data
```

Later:

```text
photo/screenshot/PDF/DOCX
  -> validated upload
  -> extraction
  -> ProductKnowledge
  -> user review/correction
  -> simulation
```

This keeps multimodal ingestion separate from consumer dynamics.

## Simulation execution evolution

A normal run is one request. The client chooses a `run_id`, polls `progress/{run_id}` while it waits, and can cancel. Cancelling also closes the connection to the model.

Full Live writes out every conversation, which can take hours, so it is a background job in the same process:

```text
POST full-live -> job id -> poll status -> fetch result
```

Extra runs for ranges and what-if launches use worker processes. Jobs and progress are kept in memory, so a restart loses them. Do not introduce Redis/queues before this is demonstrated as necessary.

## Product evaluation and launch market

```text
population plan (age, work, family, income) -> traits -> social graph
product pitch -> model reads the product -> model answers for a panel of consumers
             -> answers matched to everyone else -> starting beliefs and intent
rounds: adverts -> conversations -> belief updates -> purchases -> reviews
extra runs in worker processes -> ranges
```

The model runs before the first round and, optionally, after the last one to write out conversations. It never runs inside a round. When the person picked the model, a failure stops the run with a reason. When the choice was left to the server, the run continues on the built-in rules and says so. See [ADR-016](../decisions/ADR-016-model-judged-products-and-launch-market.md) and [ADR-017](../decisions/ADR-017-choosing-the-model-and-local-judging.md).

## Social topology — V3

The persistent network is a single multiplex NetworkX graph. Edges can carry several `social_layers` at once—for example household + local, or workplace + online—and retain a `primary_layer`, per-layer strengths, interaction opportunity, directional trust, and interaction history.

Large membership groups are not cliques. Household cohorts are small enough to connect directly; workplace, education, local, and online layers have hard per-agent contact caps. Affinity KNN fills remaining target social degree, after which bounded triadic closure and structured weak bridges are added.

`K` is a candidate/fill scale rather than a literal friend count. Product salience and disagreement do not form the persistent network; they affect which existing edges become active conversations.

Geographic identifiers are abstract synthetic cohorts rather than real named places unless future empirical geography is supplied.

The current V3 calibration keeps the graph fully connected at 250, 1,000, and 5,000 agents while preserving heterogeneous degree and explicit household/workplace/local/education/online pathways. At 1,000 agents the median degree is 14 to 15, weak edges are 4.8% of the graph, and 36% to 37% of edges carry more than one social layer. These are engineering calibration measurements rather than claims about empirical social-network distributions.

## Large population UI

The map draws every person as a dot on a canvas, also at 5,000. It does not draw the whole network. Lines appear only for conversations around the moment being played, and for the selected person. People are placed in clusters, by town unless the reader picks another grouping. See [ADR-018](../decisions/ADR-018-results-as-a-story-and-two-themes.md).

## Conversation execution

Every consumer is stateful, but there is no permanent LLM instance per consumer.

```text
Agent A + Agent B + what each has heard about the product
   -> conversation router
   -> seeded interaction in Python
   -> evidence by topic
   -> opinion aggregation

after the last round
   -> the most important conversations, or all of them in Full Live
   -> shared LLM writes them out
   -> checked wording, or the built-in wording when it fails the check
```

This controls cost and keeps the rounds independent of any model.

## Reliability principles

- seeded randomness;
- immutable/frozen round snapshots in the full engine;
- LLM answers parsed into bounded values;
- a run that was asked to use a model stops when that model fails;
- built-in wording when a written conversation fails its check;
- explicit state ranges;
- thin API handlers;
- regression tests for behavioural invariants;
- no synthetic-to-real prediction claims without validation.
