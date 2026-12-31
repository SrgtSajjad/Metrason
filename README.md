# Metrason

Pure-Python implementation of the **Metrason** two-player masonry strategy game with Negamax Alpha-Beta search, offline-trained ML evaluation (Ridge Regression exported to JSON), an interactive CLI demo, reproducible benchmarks, and a **playable Pyodide + HTML5 Canvas web app on GitHub Pages**.

**Play Live:** https://srgtsajjad.github.io/Metrason/

## Highlights

- **Pure-Python stdlib core (`src/metrason/`):** Zero runtime dependencies — the exact same engine and AI agents run in CLI, tests, benchmarks, and in-browser via **Pyodide**.
- **Strict decoupling:** `Game` owns rules/state/legality/termination; `Env` wraps `Game` for episodes/benchmarks; `Agent` depends only on `Game` / `GameState`.
- **Rule fidelity:** Enforces PDF §5.3 capture priority (in-pyramid beats fringe on the same row), reference-counted cap blocking (§7), stalemate/win rules (§8–§9), and configurable loop/repetition guards.
- **Modular variants & themes:** `span = 15`, `ncaps = 3`, `cap_spawn` (`classic_random` default; optional `symmetric_mirror` & `fixed`), `winner_rule` (`standard`, `caps_tiebreak`), `move_filters` (`no_cap_on_ground`), custom `end_conditions`, and pluggable illustrated UI themes (`web/themes.json`: **`Classic Meadow`** with original C3P artwork & **`Victorian London (1900s)`** with glossy jet-black silk top hats).
- **Playable Web App UX:** Pyodide Web Worker (non-freezing AI turns), HvH / HvAI / AIvAI (Play/Pause/Step), Config drawer, visual **Rules** modal powered by active theme sprites, and mobile-responsive layout.
- **Offline ML, lightweight inference:** `scripts/train_eval.py` trains zero-intercept Ridge Regression on self-play games and exports `models/ridge_v1.json`; `JsonLinearEval` scores positions in pure Python.

## Proposed Variant — *Grounded Metrason*

Alongside classic Metrason, our finalized proposed variant keeps `span = 15`, `ncaps = 3`, and `cap_spawn = "classic_random"` while adding:
- **`no_cap_on_ground`** — caps never spawn on row 0, and reserve caps cannot be placed on row 0.
- **`caps_tiebreak`** — breaks mixed highest-row stalemate ties by total caps owned.
- **Safety loop guards** — draw after `20` consecutive cap retrievals or `3`-fold repetition.

Try it in CLI (now enabled **by default**; pass `--classic` for original PDF rules):
```bash
metrason --mode hvai --orange ab-ridge --rose ab-ridge --depth 3
metrason --mode hvai --classic --orange ab-ridge --rose ab-ridge --depth 3
```

## Quickstart

```bash
pip install -e .
pip install -r requirements-dev.txt
```

### Run Checks
```bash
ruff check .
pytest
```

### Play in Terminal (CLI)
```bash
# Human vs Alpha-Beta (ML Ridge evaluator)
metrason --mode hvai --orange ab-ridge --rose ab-ridge --depth 3

# AI vs AI showcase
metrason --mode aivai --orange ab-ridge --rose ab-heuristic --depth 3 --delay 0.2

# Human vs Human with custom variant hooks
metrason --mode hvh --span 13 --spawn symmetric_mirror --winner-rule caps_tiebreak
```

### Train ML Evaluator & Run Benchmarks
```bash
# Train self-play Ridge Regression weights (supports --bootstrap-from for v2)
python scripts/train_eval.py --games 250 --span 15 --ncaps 3 --depth 2 --out models/ridge_v1.json

# Run color-swapped round-robin tournament + ablations + regenerate report
python scripts/benchmark.py --span 15 --ncaps 3 --pairs 8 --time-limit-ms 80 --seed 42
```

### Preview Web App Locally
```bash
python scripts/build_pages.py
python -m http.server 8000 --directory web
# Open http://localhost:8000/
```

## Benchmark Snapshot (`span = 15`, 336 Color-Swapped Games)

Full tables, head-to-head matrix, ablations, and learned weights: [docs/07-evaluation-report.md](docs/07-evaluation-report.md).

| Rank | Agent | W-L-D | Score % | Avg ms | Avg Nodes | Avg Depth |
| ---: | --- | :---: | ---: | ---: | ---: | ---: |
| 1 | `AB(Ridge_v1,d=3)` | 76-20-0 | 79.2% | 2.12 | 105 | 2.96 |
| 2 | `Greedy(Ridge_v1)` | 66-30-0 | 68.8% | 0.10 | 5 | 1.00 |
| 3 | `AB(Ridge_v1,d=2)` | 65-31-0 | 67.7% | 0.57 | 28 | 1.98 |
| 4 | `AB(Heuristic,d=3)` | 53-43-0 | 55.2% | 2.26 | 113 | 2.97 |
| 5 | `AB(Heuristic,d=2)` | 49-47-0 | 51.0% | 0.60 | 29 | 1.99 |
| 6 | `Greedy(Heuristic)` | 27-69-0 | 28.1% | 0.10 | 5 | 1.00 |
| 7 | `Random` | 0-96-0 | 0.0% | 0.01 | 6 | 0.00 |

- **Search ablation (`span=6, d=3`):** **56.2% node reduction** (`70.5 → 30.9` avg nodes) with Alpha-Beta + TT + Move Ordering.
- **First vs Second player:** Orange `38.4%` vs Rose `61.6%` (`51.2% stalemate_win`, `48.8% all_caps`).

## Deliverables Mapping

| Assignment Item | Location |
| --- | --- |
| Problem statement (original + proposed variant) | [docs/01-problem-statement.md](docs/01-problem-statement.md) |
| Core game rules (`Game` class & pluggable hooks) | [src/metrason/game.py](src/metrason/game.py), [src/metrason/rules/](src/metrason/rules/) |
| Simulation environment (`Env` & ASCII renderer) | [src/metrason/env.py](src/metrason/env.py) |
| Decoupled `Agent` & `AlphaBetaAgent` | [src/metrason/agents/](src/metrason/agents/) |
| ML `Eval` design & training (`Ridge Regression`) | [docs/04-ai-and-ml-eval.md](docs/04-ai-and-ml-eval.md), [scripts/train_eval.py](scripts/train_eval.py), [models/ridge_v1.json](models/ridge_v1.json), [src/metrason/evals/linear_json.py](src/metrason/evals/linear_json.py) |
| Benchmarking & performance evaluation | [scripts/benchmark.py](scripts/benchmark.py), [benchmarks/](benchmarks/), [docs/07-evaluation-report.md](docs/07-evaluation-report.md) |
| Mandatory demos (Alpha-Beta vs Human / Random / Greedy) | CLI: [src/metrason/cli.py](src/metrason/cli.py) · Web: [web/](web/) & https://srgtsajjad.github.io/Metrason/ |
| Tests & CI | [tests/](tests/) (`46` passing), [.github/workflows/ci.yml](.github/workflows/ci.yml), [.github/workflows/pages.yml](.github/workflows/pages.yml) |

## Documentation

- [01 — Problem Statement & Variant Axes](docs/01-problem-statement.md)
- [02 — Architecture & Repository Layout](docs/02-architecture.md)
- [03 — Game Rules & State Representation Spec](docs/03-game-rules-spec.md)
- [04 — AI Agents, ML Eval & Metrics](docs/04-ai-and-ml-eval.md)
- [05 — Web UI & Theme System](docs/05-web-ui-and-themes.md)
- [07 — Evaluation & Benchmarking Report](docs/07-evaluation-report.md)
- [Backlog](docs/backlog.md) · [Decisions](docs/decisions.md) · [GitHub Workflow](docs/github-workflow.md)
