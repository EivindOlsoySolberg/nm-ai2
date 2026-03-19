# Astar Island

A modular Python project for the Astar Island challenge, focused on a simple but working end-to-end live pipeline.

The current goal is not to build the strongest model yet. The goal is to make it easy to:

- fetch the active round
- observe the simulator through the real API
- build world state per seed
- generate safe submit-ready probability tensors
- inspect what happened after a run
- improve observation policy and models incrementally

## Project layout

```text
Astar Island/
|-- main.py
|-- run_live.py
|-- verify_round.py
|-- render_report.py
|-- requirements.txt
|-- astar/
|   |-- api/          # REST client for Astar Island
|   |-- analysis/     # validation and debug summaries
|   |-- data/         # cached observations, predictions, manifests
|   |-- experiments/  # observation policy and run orchestration
|   |-- features/     # feature extraction from world state
|   |-- models/       # baseline, rule-based, probabilistic models
|   |-- utils/        # probability, grid, logging helpers
|   |-- config.py     # env-backed live settings
|   |-- types.py
|   `-- world.py
`-- tests/
```

## What the live pipeline does

`run_live.py` performs the following flow:

1. reads token and runtime settings from environment
2. fetches the active round unless `--round-id` is provided
3. fetches round details and initial states
4. allocates remaining query budget across all seeds
5. runs a simple observation policy using real `/simulate` calls
6. updates `WorldState` with every observation
7. generates a full `H x W x 6` prediction tensor per seed
8. validates the tensor before saving or submitting
9. saves observations, predictions, and a run manifest locally
10. optionally submits predictions when `--submit` is used

## Install

Python 3.11+ is required.

```bash
pip install -r requirements.txt
```

## Authentication

Set your Astar Island JWT token in the environment:

```bash
set ASTAR_ACCESS_TOKEN=your_jwt_token
```

Optional runtime settings:

```bash
set ASTAR_BASE_URL=https://api.ainm.no/astar-island
set ASTAR_QUERIES_PER_SEED=4
set ASTAR_MAX_TOTAL_QUERIES=20
set ASTAR_VIEWPORT_SIZE=15
set ASTAR_PROBABILITY_FLOOR=0.01
set ASTAR_DRY_RUN=true
```

## Run the offline demo

This uses synthetic observations and does not hit the API:

```bash
python main.py
```

## Run the live pipeline

Dry-run is the default. That means:

- real round data is fetched
- real simulation queries are used
- predictions are generated and stored locally
- nothing is submitted to the `/submit` endpoint

Run the live pipeline:

```bash
python run_live.py --model rule_based
```

Example with explicit tuning:

```bash
python run_live.py --model probabilistic --queries-per-seed 4 --max-total-queries 20 --viewport-size 15
```

Submit for real:

```bash
python run_live.py --model rule_based --submit
```

You can also target a specific round:

```bash
python run_live.py --round-id <round_id>
```

## Verify round status and submissions

Use this to confirm whether you actually submitted predictions for all 5 seeds:

```bash
python verify_round.py
```

You can also target a specific round:

```bash
python verify_round.py --round-id <round_id>
```

The script checks:

- active or specified round details
- current budget if the round is active
- your team entry from `/my-rounds`
- submitted predictions from `/my-predictions/<round_id>`
- latest local prediction directory for that round

This is the fastest way to see whether a `0 score` came from missing submissions.

## Where artifacts are stored

- Observations: `astar/data/cache/<round_id>/seed_<n>/observation_*.json`
- Predictions: `astar/data/predictions/<round_id>/<timestamp>/seed_<n>_prediction.json`
- Reports: `astar/data/reports/<round_id>/<timestamp>/visual_report.html`
- Run manifests: `astar/data/runs/<timestamp>_live_round_<round_id>.json`

Each saved prediction includes:

- round id
- seed index
- tensor shape metadata
- initial grid metadata
- initial settlements metadata
- validation summary
- query plan
- debug report
- the full prediction tensor

## Render an HTML + SVG report

After a live run, generate a local visual report from the saved predictions:

```bash
python render_report.py
```

Use a specific prediction directory if needed:

```bash
python render_report.py --prediction-dir "astar/data/predictions/<round_id>/<timestamp>"
```

The generated report is a static HTML file with inline SVG and shows, per seed:

- initial terrain map
- predicted argmax map
- confidence map
- observed viewport overlays
- the actual cached query results from `/simulate`
- initial settlement markers
- compact debug metadata

## Current observation policy

The current policy is intentionally simple and easy to replace:

- prioritize windows around initial settlements
- prioritize coastal settlements and likely port zones
- prioritize midpoint regions between nearby settlements as rough conflict zones
- fall back to a scored coverage scan over the map

This lives in `astar/experiments/observation.py`.

## Current prediction pipeline

The current live runner:

- builds a `WorldState` for each seed from initial state + observations
- uses a pluggable model (`baseline`, `rule_based`, or `probabilistic`)
- enforces a probability floor on all 6 classes
- renormalizes every cell so probabilities sum to exactly 1
- validates shape, sums, and floor before local save / submit

## Logging and debug output

The live runner logs:

- which round is being used
- available and planned query budget
- which viewports were queried
- why each viewport was selected
- per-seed progress and completion
- where predictions were written

The saved manifest also includes compact debug summaries per seed.

## Easiest places to improve next

- `astar/experiments/observation.py`
  Improve viewport acquisition strategy.
- `astar/models/rule_based.py`
  Improve the main heuristic model without changing the pipeline.
- `astar/models/probabilistic.py`
  Make better use of observation counts and neighborhood evidence.
- `astar/features/extractor.py`
  Add richer features for coastlines, expansion fronts, and conflict density.

## Tests

```bash
python -m pytest tests
```

If `pytest` is not installed in the current environment, install dependencies first with `pip install -r requirements.txt`.
