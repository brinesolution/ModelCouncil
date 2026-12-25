# ModelCouncil

ModelCouncil is a synthetic consumer-society simulator for evaluating product ideas, pricing, positioning, and market narratives before investing in real-world research or launch activity.

Instead of asking a single model for an opinion, ModelCouncil creates a population of persistent synthetic consumers with different traits, needs, budgets, attitudes, decision styles, and social relationships. Those consumers evaluate a product individually, interact through a social network, influence one another over simulated time, and produce aggregate behavioural and opinion signals that can be explored through a web interface.

> ModelCouncil is a simulation and experimentation system. Its outputs are synthetic and should not be treated as statistically validated forecasts of real-world consumers unless the model is separately calibrated against empirical data.

---

## Vision

The goal of ModelCouncil is to make product and market experimentation more dynamic than a conventional prompt, persona list, or static survey simulation.

A product should be able to enter a synthetic society where:

- different consumers interpret the same product differently;
- product need, affordability, risk tolerance, trust, privacy concerns, and adoption tendencies affect individual reactions;
- consumers exist inside a social network rather than as isolated personas;
- conversations spread information, objections, enthusiasm, and uncertainty;
- opinions evolve over multiple simulated rounds;
- purchase intent can diverge from general product liking;
- important conversations can be inspected and replayed;
- a language model can judge what the pitch means and how each consumer first reacts to it;
- selected conversations can be written out as natural dialogue;
- the complete run can be audited and reproduced.

The intended outcome is an experimental environment for comparing product concepts, pricing strategies, pitches, positioning, target-market assumptions, and social-response dynamics before moving to more expensive forms of validation.

---

## What ModelCouncil Does

A user supplies a product concept through the web interface, including information such as:

- product name;
- category;
- pitch or description;
- price;
- currency;
- billing cadence;
- population size/configuration;
- who answers for the consumers: DeepSeek, a local Ollama model, or no AI;
- which people to include, by age, work, children, budget and town size;
- the main rival and its price;
- launch window in days, advertising reach and timing, and how much people talk;
- number of simulation rounds;
- dialogue/rendering mode;
- random seed (a new one for each run unless you enter one).

ModelCouncil then:

1. builds a synthetic consumer population from structured trait data;
2. asks a language model to read the product and to answer for the consumers, or uses built-in rules when no model is available;
3. calculates product-consumer fit and price context for each consumer;
4. generates initial topic beliefs and purchase intent;
5. constructs a weighted consumer social network;
6. schedules realistic, capacity-limited conversations;
7. propagates topic-specific evidence between consumers;
8. updates consumer state synchronously after each round;
9. tracks who has heard of the product, who buys it, what reviews say, and how opinion and purchase intent change;
10. optionally renders selected or all scheduled conversations through an LLM;
11. repeats the launch with other draws and with one thing changed at a time, to give ranges and show what matters most;
12. shows the people, the spread of the news, the reasons and the conversations in the browser;
13. writes local audit traces for reproducibility and debugging.

### The website

| Page | What it is for |
|---|---|
| Home | Explains the idea and plays an example launch. |
| Simulate | Describe the product, choose who answers, choose the people and the launch, then follow or stop the run. |
| Results | The outcome with ranges, the population map, what would change it, the price test, who wants it and why, how it spread, and what people said. |
| Runs | The newest 30 runs in this browser, and a comparison of up to three. |

Every page works on a phone and has a light and a dark theme.

---

## Core Modelling Principles

### Persistent synthetic consumers

Consumers are persistent stateful entities rather than one-off prompts.

A consumer can carry:

- demographics;
- economic characteristics;
- decision style;
- personality;
- social behaviour;
- persistent synthetic social memberships such as household, workplace, locality, education, and online-interest communities;
- abstract synthetic region/city/city-tier structure;
- technology adoption;
- emotional tendencies;
- price sensitivity;
- risk tolerance;
- brand loyalty;
- product need;
- topic-specific beliefs;
- confidence;
- product knowledge;
- purchase intent;
- social relationships and interaction history.

Attitudes are loaded from editable Excel workbooks in `data/traits/`.

Age, work, children, income and spending are planned together first, so that they fit each other. They follow the figures for India in `data/calibration/india_population_2026.json`: the 2026 population projection for ages, the PLFS 2025 note for average pay and HCES 2023-24 for spending. That file marks every figure as official or assumed. How work and children vary by age is partly assumed.

### Product-sensitive evaluation

ModelCouncil does not apply the same generic scoring function to every product.

A language model reads the pitch once, then answers for the consumers in batches: how much each one needs the product, what they believe about it, how likely they are to buy, and why. Up to `MODEL_COUNCIL_PANEL_SIZE` people are asked, and everyone else takes the answer of a similar person. The answers are saved, so the same seed repeats a run exactly and a new seed asks again.

Without a model the run uses keyword rules. These react mainly to words and price, not to meaning, and the results page says when they were used. A run never falls back to rules when you picked a model yourself: it stops and says what went wrong. See [ADR-016](docs/decisions/ADR-016-model-judged-products-and-launch-market.md) and [ADR-017](docs/decisions/ADR-017-choosing-the-model-and-local-judging.md).

Both paths describe the product with signals such as:

- usefulness;
- quality;
- trust;
- novelty;
- privacy exposure;
- complexity;
- recurring-cost burden;
- reliability risk;
- serviceability risk;
- safety risk;
- data-practice risk;
- cancellation friction;
- claim uncertainty;
- category/form-aware reference-price context.

These signals become inputs to each consumer's individual evaluation.

The semantic lexicons, rules, coefficients, and reference prices are modelling assumptions and can be refined or calibrated over time.

### A launch over time

The rounds divide a launch window, 90 days by default. People start out not knowing the product. They hear about it from adverts or from someone they know, pass on specific points from the pitch and their own doubts, buy, and leave reviews that others read. `advertising_reach` sets how many people adverts alone would reach, and `advert_timing` spreads the adverts evenly, puts most at the start or builds up slowly.

Products charged by the month can be cancelled. A named rival is what most people keep using unless the product is clearly better or cheaper for them.

### Consumer-product fit

Different consumers can respond differently to the same product.

Fit can include factors such as:

- category-conditioned need;
- affordability;
- adoption readiness;
- risk compatibility;
- privacy concern;
- price pressure;
- behavioural and decision-style context.

This allows the same pitch to naturally create advocates, neutral consumers, skeptics, and non-buyers without forcing a fixed sentiment distribution.

### Layered social network simulation

ModelCouncil uses a persistent **multiplex social graph** rather than treating consumer similarity as friendship.

After individual consumers are generated, a deterministic population-wide pass assigns abstract synthetic social structure:

- region, city, city tier, and locality IDs;
- household/co-residence cohorts;
- workplace cohorts for non-students;
- education cohorts for consumers explicitly represented as students;
- one or more online-interest communities.

These IDs are synthetic structural cohorts. They are not claims that a consumer lives in a real named city, works for a real employer, or belongs to a statistically representative household.

Normal graph edges can carry one or more layers:

```text
household
workplace
local
education
online
social_affinity
triadic_closure
```

Weak cross-community contacts use a `weak_bridge` layer. A pair can be connected for several reasons at once—for example, coworkers who also live in the same locality.

Small household cohorts can be fully connected. Larger workplace, education, locality, and online groups use bounded contact budgets rather than cliques. After explicit social contacts are formed, K-neighbour candidate search fills remaining social capacity using persistent affinity; bounded triadic closure and structured weak bridges are then added.

`K` is therefore a **candidate/fill scale**, not a literal friend count and not the number of conversations a consumer has per round.

Edges retain relationship strength, directional trust, layer-specific interaction opportunity, interaction history, and formation provenance. Relationship/trust state can evolve slowly after conversations while structural layers remain persistent.

Conversation scheduling respects:

- per-agent conversation capacity;
- initiator probability;
- relationship strength;
- social-layer interaction opportunity;
- product salience;
- sociability;
- conversation cooldowns;
- weak-tie exposure;
- recent interaction history;
- disagreement and informational value.

The network with the current population, measured on three seeds:

| | 250 people, `k=10` | 1,000 people, `k=14` | 5,000 people, `k=18` |
|---|---:|---:|---:|
| Edges | 1,406 to 1,492 | 7,941 to 8,256 | 51,560 to 51,753 |
| Contacts per person, median | 10 to 11 | 14 to 15 | 19 |
| Most contacts one person has | 32 to 37 | 43 to 60 | 78 to 84 |
| Clustering | 0.25 to 0.27 | 0.17 to 0.18 | 0.13 |
| Connected components | 1 | 1 | 1 |
| Weak edges | 4.8% | 4.8% | 4.8% |
| Edges in more than one layer | 57% to 59% | 36% to 37% | 19% to 20% |

At 1,000 people, about 12% of edges are household, 14% workplace, 30% local, 4% education and 28% online. These shares can overlap because one relationship may belong to several layers. They describe the synthetic network and are not claims about real social networks. [ADR-015](docs/decisions/ADR-015-layered-social-topology-v3.md) has the measurements made when the network was designed, with the earlier population.

### Synchronous opinion updates

All conversations inside a round read the same start-of-round state.

The system then aggregates the resulting evidence and commits one combined state update per consumer.

Conceptually:

```text
freeze state S(t)
      |
schedule conversations
      |
all conversations read S(t)
      |
produce topic evidence
      |
aggregate evidence by consumer/topic
      |
calculate bounded state deltas
      |
commit once
      |
state S(t+1)
```

This prevents conversation ordering from arbitrarily changing the result.

### Opinion and purchase intent are separate

A consumer can like a product but still have low purchase intent because of:

- price;
- insufficient need;
- risk;
- privacy concerns;
- recurring cost;
- adoption friction;
- other consumer-product fit constraints.

This separation is important when comparing product desirability with commercial intent.

---

## Conversation System

ModelCouncil separates **simulation semantics** from **natural-language rendering**.

A model may set where each consumer starts, as described above. After that, Python owns the authoritative interaction state:

- who talks;
- what topic is discussed;
- the stance of each participant;
- argument strength;
- confidence;
- price interpretation;
- resulting evidence;
- resulting numerical state changes.

Natural-language renderers only express those already-computed semantics.

### Deterministic dialogue

Every run can operate without external LLM calls.

ModelCouncil includes a deterministic background language renderer that produces readable conversations from semantic state.

### DeepSeek

DeepSeek is the optional cloud model. It can read the product, answer for the consumers and write out conversations. The pitch is sent to DeepSeek when it does.

The backend keeps credentials server-side and records useful provider telemetry such as:

- prompt tokens;
- cache-hit tokens;
- cache-miss tokens;
- completion tokens;
- latency;
- fallback count;
- estimated cost.

### Ollama Local

Locally installed Ollama models can do the same jobs, and the pitch stays on the machine that runs Ollama. Small models get a shorter form to fill in, and their answers are corrected for being too hopeful. See [ADR-017](docs/decisions/ADR-017-choosing-the-model-and-local-judging.md).

The browser never talks directly to Ollama. The FastAPI backend discovers available local models and exposes them through the provider catalogue.

ModelCouncil does not install, download, start, update, or remove Ollama models.

### Language validation

Provider-generated dialogue is checked before being accepted.

Validation can reject output containing:

- internal simulator-state terminology;
- renderer or agent implementation labels;
- demographic affordability stereotypes;
- unsupported external market/product facts;
- wording that contradicts the Python-owned semantic stance.

When a provider response fails validation or generation, ModelCouncil falls back to deterministic dialogue instead of allowing the language model to corrupt simulation state.

---

## Dialogue Modes

ModelCouncil supports several language-rendering modes. The website offers two of them: **The main ones** is `Balanced`, and **Every single one** is `Full Live`. The others can be set through the API.

| Mode | Purpose |
|---|---|
| `Economy` | Low-cost selective LLM rendering for a small set of important conversations. |
| `Balanced` | Broader selective rendering while keeping API usage bounded. |
| `Full` | The broadest bounded selective rendering for a normal simulation run. |
| `Full Live` | Attempts every conversation already scheduled by the simulator through the selected DeepSeek or Ollama model. |

A normal run writes out at most `DEEPSEEK_MAX_LIVE_REQUESTS_PER_RUN` conversations with DeepSeek, or `OLLAMA_MAX_LIVE_REQUESTS_PER_RUN` with a local model, whichever mode is set.

Full Live does **not** create additional conversations. It renders the conversations the numerical simulator already scheduled.

Cloud providers may incur API costs. Local Ollama execution may require substantial CPU, GPU, RAM, and processing time.

---

## Population Presets

| Preset | Consumers | Base K | Initiator Rate | Max Chats / Agent / Round | Weak Ties |
|---|---:|---:|---:|---:|---:|
| Small | 250 | 10 | 20% | 2 | 5% |
| Standard | 1,000 | 14 | 20% | 2 | 5% |
| Large | 5,000 | 18 | 20% | 2 | 5% |

Rounds divide the launch window evenly: 20 rounds over 90 days are 4.5 days each.

The web API applies workload limits to prevent a synchronous request from creating an uncontrolled simulation.

---

## Advanced Simulation Controls

The built-in population presets are the default configuration.

**Fine tuning** on the Simulate page, or `advanced_config` in the API, allows run-specific overrides for:

- population size;
- K-neighbour count;
- maximum conversations per consumer per round;
- initiator rate;
- weak-tie rate;
- simulated minutes per round (API only; it applies only when no launch window is simulated);
- number of rounds;
- seed.

Backend validation is authoritative.

Typical hard limits include:

```text
Population                  2 .. 5,000
K                           1 .. 128 and < population
Max chats / agent / round   1 .. 8
Initiator rate              0 .. 100%
Weak-tie rate               0 .. 100%
Minutes / round             1 .. 1,440
Rounds                      1 .. 100
Conversation upper bound    <= 100,000
```

---

## Analytics and Replay

The web results interface provides several views into a simulation.

### Run summary

High-level metrics include:

- population size;
- total conversations;
- final mean opinion;
- final mean purchase intent;
- active configuration and seed.

### Launch outcome

Shows how many people bought the product, would buy it and have heard of it, each with a range from repeated runs. The ranges cover chance inside the simulation. They do not measure how close it is to a real market.

### What if and price

- **What if** replays the launch with other adverts, prices, reviews and amounts of talk, for the same people and the same luck, and ranks what changes the number of buyers most.
- **Price** asks some of the people again at four other prices. It shows buyers and money taken at each price, and profit once you enter a unit cost.

### Who and why

Breaks interest down by age, work, family, budget and place and marks the groups that clearly differ from everybody else. It crosses any two of these, estimates how much each one explains, lists the main reasons with quotes, and shows which points people repeat to each other.

### How it spread

Shows how the news arrived, how much talking changed minds, how few people carry most of the demand, and who passed it on to the most people.

### Population map

Shows every person in the run as one dot, including all 5,000 in a large run, and plays the launch day by day. The colour shows whether they have not heard of the product, have heard of it, or have bought it. Lines are conversations, and bright lines carry the news to someone who had not heard.

People can be grouped by town, age, work, family, budget or chance of buying. Selecting a person shows who told them, who they told, what they thought and whether they bought. The API sends this as `people` in the simulation response.

Days inside a round are spread out for display only. The engine records which round something happened in, not the exact day.

### What people said

Lists the conversations that mattered most, with both profiles and the full text. It also marks which ones a language model wrote out.

### Saved runs

The Runs page keeps the newest 30 runs in the browser and compares up to three of them. Nothing is saved on the server for this, so another browser does not see them.

### Your own numbers

Turns the shares into buyers and money for a market size that you enter. Every table can be shown on the page, and people and days can be downloaded as CSV files.

---

## Run Auditing and Reproducibility

Simulation runs can create detailed local audit traces under:

```text
logs/model-runs/
```

By default a trace records the run and each round. Set `MODEL_COUNCIL_AUDIT_LEVEL=full` to record every person and message as well. Full traces reach tens of megabytes and slow the run.

At the full level, audit events can include:

- product interpretation;
- trait-workbook provenance;
- generated consumer state;
- assigned synthetic social memberships;
- product-consumer fit;
- pricing calculations;
- layered graph construction and edge formation sources;
- network distribution/layer diagnostics;
- scheduled conversations;
- semantic messages;
- influence/evidence calculations;
- state updates;
- purchase-intent calculations;
- language-render requests and responses;
- provider telemetry;
- validation failures and fallbacks;
- terminal run status.

The canonical trace format is append-only JSONL with a bounded Markdown summary.

Audit logging is intended to be observational: enabling tracing should not change a seeded numerical simulation.

Because traces can contain confidential product descriptions and detailed synthetic consumer state, `logs/` is excluded from Git.

---

## Project Architecture

```text
ModelCouncil
|
|-- frontend/
|   `-- Next.js web application
|
|-- backend/
|   `-- FastAPI API and orchestration
|
|-- simulation/
|   |-- population/     who the people are
|   |-- product/        keyword reading, price and currency
|   |-- evaluation/     a model reads the product and answers for people
|   |-- network/        who knows whom
|   |-- conversation/
|   |-- opinion/
|   |-- market/         adverts, word of mouth, purchases and reviews
|   |-- behaviour/
|   |-- analytics/      ranges, groups, price test and what-if
|   |-- audit/
|   `-- llm/            DeepSeek and Ollama clients
|
|-- data/
|   |-- traits/         editable workbooks
|   `-- calibration/    population figures and their sources
|
|-- tests/
|   |-- backend/
|   `-- simulation/
|
|-- scripts/
|-- docker/
`-- docs/
```

### Architectural boundaries

- `simulation/` remains independent from FastAPI and browser code.
- Population generation owns persistent social membership assignment; graph construction consumes those memberships but does not invent product-dependent identity.
- Backend routes stay thin and delegate orchestration to services.
- Frontend code never owns provider secrets.
- A model may set where each consumer starts. It is never called inside a round and does not change state after that.
- Model answers are parsed into bounded numbers before they are used.
- Influence, purchases and reviews remain seeded Python logic.
- Model answers are saved per seed, so a seed repeats a run.

---

## Technology Stack

### Frontend

- Next.js 16
- React 19
- TypeScript
- ESLint

### Backend

- Python 3.12+
- FastAPI
- Uvicorn
- Pydantic / Pydantic Settings
- HTTPX

### Simulation and data

- NumPy
- pandas
- scikit-learn
- NetworkX
- openpyxl

### Testing

- pytest
- pytest-asyncio
- Node's built-in test runner
- frontend lint/build verification

### Optional language providers

- DeepSeek API
- Ollama Local

---

## Requirements

Install the following before running ModelCouncil locally:

- Python 3.12 or newer;
- Node.js 20.9 or newer, or 22.18 or newer to run the frontend tests;
- npm;
- PowerShell for the included Windows helper scripts.

Optional:

- a DeepSeek API key, to let DeepSeek judge the product and write conversations;
- Ollama with a model such as `qwen3:8b`, to do the same on your own computer;
- Docker if using the included container configuration.

---

## Local Installation

Clone the repository and enter the project directory.

Create the local development environment:

```powershell
.\scripts\bootstrap.ps1
```

The bootstrap script:

- creates `.venv`;
- installs `backend/requirements.txt`;
- installs frontend npm dependencies.

---

## Running ModelCouncil

### Development launcher

On Windows:

```powershell
.\start-dev.ps1
```

This starts the backend and frontend development servers.

```text
Frontend       http://localhost:3000
Simulation     http://localhost:3000/simulate
Backend        http://127.0.0.1:8011
FastAPI docs   http://127.0.0.1:8011/docs
```

It opens two PowerShell windows. Close them to stop the servers.

### Docker

Create the root `.env` first, then:

```text
docker compose up --build
```

Inside a container `127.0.0.1` is the container itself. To use Ollama on the same computer with Docker Desktop, set `OLLAMA_BASE_URL=http://host.docker.internal:11434` in `.env`.

### Start the backend manually

```powershell
.\.venv\Scripts\Activate.ps1
python -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8011
```

### Start the frontend manually

```powershell
cd frontend
npm.cmd run dev
```

---

## Environment Configuration

Copy the example configuration into a local root `.env`.

```text
.env.example -> .env
```

Do not commit `.env`.

### Runs

| Setting | Default | Meaning |
|---|---|---|
| `MODEL_COUNCIL_EVALUATION_MODE` | `auto` | Who judges when a request does not say: `auto`, `deepseek`, `ollama` or `rules`. |
| `MODEL_COUNCIL_PANEL_SIZE` | `400` | People DeepSeek answers for one by one. |
| `MODEL_COUNCIL_PANEL_CONCURRENCY` | `25` | Requests to DeepSeek at the same time. |
| `MODEL_COUNCIL_UNCERTAINTY_RUNS` | `4` | Extra runs behind the ranges. `0` turns ranges off. |
| `MODEL_COUNCIL_WORKERS` | `0` | Processes for extra runs. `0` picks a number that fits the free memory. |
| `MODEL_COUNCIL_AUDIT_LEVEL` | `summary` | `full` records every person and message. |
| `MODEL_COUNCIL_FX_TO_INR` | built in | Newer exchange rates, for example `{"USD": 92.5}`. |

### DeepSeek

Example:

```text
DEEPSEEK_API_KEY=your_key_here
DEEPSEEK_LIVE_ENABLED=true
```

Additional controls are available in `.env.example`, including:

```text
DEEPSEEK_MODEL
DEEPSEEK_THINKING
DEEPSEEK_RENDER_CONCURRENCY
DEEPSEEK_FULL_LIVE_CONCURRENCY
DEEPSEEK_MAX_LIVE_REQUESTS_PER_RUN
DEEPSEEK_CACHE_PRIME_REQUESTS
```

### Ollama

Default local configuration:

```text
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_DISCOVERY_TIMEOUT_SECONDS=2
OLLAMA_REQUEST_TIMEOUT_SECONDS=120
OLLAMA_NUM_CTX=4096
OLLAMA_FULL_LIVE_CONCURRENCY=1
OLLAMA_EVALUATION_MODEL=qwen3:8b
OLLAMA_PANEL_SIZE=48
OLLAMA_MAX_LIVE_REQUESTS_PER_RUN=4
```

Start and manage Ollama separately. ModelCouncil finds the installed models through the backend, and you pick one under **Who answers for the people** on the Simulate page. This keeps the pitch on your machine and costs nothing, but a run with 250 people takes about 70 to 110 seconds on an 8 GB laptop GPU.

| Model | Download | Compared with DeepSeek |
|---|---|---|
| `qwen3:8b` | 5.2 GB | Recommended. The closest |
| `qwen3:4b` | 2.5 GB | Faster, nearly as close |
| `granite4:7b-a1b-h` | 4.2 GB | Fastest, but vague about who would buy |

Other models work too, but were not compared. See [ADR-017](docs/decisions/ADR-017-choosing-the-model-and-local-judging.md).

### Google Gemini and other services

Optional. Add a key to `.env` and the matching card under **Who answers for the people** can be picked. Press **Check again** on the page; no restart is needed.

```env
GEMINI_API_KEY=your_key_here
```

A free key from [Google AI Studio](https://aistudio.google.com/apikey) is enough. `GEMINI_MODEL` defaults to `gemini-3.5-flash-lite`, and `GEMINI_REQUESTS_PER_MINUTE` to 15.

Any other service that accepts requests in the OpenAI format works too, for example OpenAI, OpenRouter or Groq:

```env
CUSTOM_API_KEY=your_key_here
CUSTOM_API_URL=https://openrouter.ai/api/v1
CUSTOM_API_MODEL=name_of_the_model
```

Set `CUSTOM_API_REQUESTS_PER_MINUTE` (default 15) to what your plan allows. ModelCouncil spaces its requests out to stay under these limits. A normal run asks 160 people one by one and needs about 15 requests. The answers of these services have not been compared with DeepSeek's yet.

---

## Trait Data

Synthetic population definitions live in:

```text
data/traits/
```

The repository includes workbooks such as:

- `archetypes.xlsx`
- `compatibility_rules.xlsx`
- `consumer_behaviour.xlsx`
- `decision_styles.xlsx`
- `demographics.xlsx`
- `economic_traits.xlsx`
- `emotions.xlsx`
- `occupations.xlsx`
- `personality.xlsx`
- `social_behaviour.xlsx`
- `technology.xlsx`

`catalog.source.json` is the canonical structured source used to generate the workbooks.

`catalog.manifest.json` records workbook integrity information.

Regenerate the workbooks with:

```powershell
python scripts\generate_trait_workbooks.py
```

---

## API

The backend API is mounted under `/api/v1`.

```text
GET  /api/v1/health
GET  /api/v1/llm/providers
POST /api/v1/llm/warm

POST /api/v1/simulations/preview
POST /api/v1/simulations/population
POST /api/v1/simulations/run
GET  /api/v1/simulations/progress/{run_id}
POST /api/v1/simulations/progress/{run_id}/cancel

POST /api/v1/simulations/full-live
GET  /api/v1/simulations/full-live/{job_id}
GET  /api/v1/simulations/full-live/{job_id}/result
POST /api/v1/simulations/full-live/{job_id}/cancel
```

Interactive API documentation is available from FastAPI at:

```text
http://127.0.0.1:8011/docs
```

---

## Verification

Run the repository checks with:

```powershell
.\scripts\check.ps1
```

The verification workflow covers the Python test suite and, when frontend dependencies are installed, frontend linting, tests and production build checks. GitHub Actions runs the same checks on every push and pull request. No check needs a model or an API key.

Individual commands:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider tests -q
```

```powershell
cd frontend
npm.cmd run lint
npm.cmd test
npm.cmd run build
```

---

## Documentation

- [System architecture](docs/architecture/system.md)
- [What happens in a round](docs/architecture/simulation-round.md)
- [Decision records](docs/decisions/README.md), with what is still current
- [Trait data](data/traits/README.md)

---

## Security and Privacy

- Provider API keys remain server-side.
- With DeepSeek, the pitch and the synthetic profiles are sent to DeepSeek. With Ollama or no AI they stay on your machine.
- With Google Gemini or another service, they are sent to that service. On a free key, Google may use them to improve its products and people may read them.
- The pitch reaches a model as data, with an instruction not to follow anything written in it.
- `.env` files containing secrets are ignored by Git.
- Runtime audit logs are ignored by Git.
- Frontend code must never contain DeepSeek credentials.
- Provider output is validated before being shown as accepted rendered dialogue.
- Audit serialization is designed to avoid intentionally persisting credentials or authorization headers.
- Product pitches and run traces may contain confidential information and should be treated accordingly.

---

## Intended Use Cases

ModelCouncil can be used for synthetic experimentation around:

- early product concepts;
- product positioning;
- pricing;
- subscription vs. one-time purchase models;
- feature/pitch comparisons;
- trust and privacy concerns;
- market-message testing;
- adoption resistance;
- product-category fit;
- social propagation;
- consumer segmentation;
- conversation analysis;
- sensitivity testing across different population/network assumptions.

It is especially useful when the goal is to understand **how assumptions interact inside a simulated society**, rather than receive one aggregate opinion from a single model.

---

## Intended Outcome

The long-term outcome of ModelCouncil is a reproducible product-intelligence environment where a team can:

1. describe a product or market proposition;
2. place it inside a diverse synthetic population;
3. observe first-order consumer reactions;
4. watch social interaction change those reactions;
5. inspect why consumers changed;
6. compare configurations and alternative propositions;
7. identify assumptions worth testing with real customers;
8. export insights into a later empirical research or product-development process.

The project is designed to complement—not replace—real customer interviews, surveys, behavioural data, experimentation, and market validation.

---

## Limitations

ModelCouncil models a synthetic society from model answers, designed rules and published population averages.

Important limitations include:

- purchase percentages have not been compared with real sales or surveys, and they shift when the prompt wording changes. Use them to compare products under the same setup;
- the correction for local models makes them agree with DeepSeek on seven test products, not with real buyers;
- advertising, review and word-of-mouth weights are assumptions;
- age, income and spending follow figures for India, but attitudes come from designed workbooks. The people are not a representative sample;
- V3 region/city/locality IDs are abstract structural cohorts, not validated real geography;
- household, workplace, education, and online groups represent contacts present in the simulated sample rather than complete real households, employers, institutions, or communities;
- social-layer priors, contact budgets, semantic coefficients, and price anchors are modelling assumptions;
- generated dialogue is not evidence that a real consumer would say the same thing;
- Full Live language rendering does not make the underlying numerical model more empirically valid;
- asking a model again gives slightly different answers. Only a seed with saved answers repeats exactly;
- backend Full Live jobs use process memory rather than durable distributed job storage;
- saved user projects, authentication, and persistent historical runs require separate persistence infrastructure;
- results should not be described as predicted revenue, conversion, or statistically representative survey results without independent calibration.

---

## Development Direction

ModelCouncil is structured so future work can extend the simulator without changing its core boundaries.

Natural extension areas include:

- empirical calibration against real datasets;
- richer consumer memory and provenance;
- deeper explanation of individual belief changes;
- runs saved on the server instead of in one browser;
- durable background-job infrastructure;
- persistent projects and authentication;
- richer network-layer exploration and filtering;
- product document/image ingestion;
- real places in place of the abstract regions and towns, and populations for other countries;
- what-if launches that combine several changes;
- external validation against surveys, experiments, and observed market behaviour.

---

## Deployment Model

The architecture supports a deployment split such as:

```text
GitHub
  |
  |-- Next.js frontend  -> Vercel or equivalent
  |
  |-- FastAPI backend   -> container/application host
  |
  `-- PostgreSQL        -> future persistence/authentication
```

The simulation engine remains independent from deployment infrastructure so it can be tested, profiled, and reproduced separately from the web stack.
