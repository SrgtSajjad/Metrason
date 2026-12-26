# 02 — Architecture & Repository Layout

## Guiding Principles

1. **Pure-Python core:** `src/metrason/` uses **only the Python standard library** so the exact same code runs locally (CLI, tests, benchmarks) **and** in the browser via **Pyodide** on GitHub Pages.
2. **Strict decoupling:**
   - `Game` owns rules, legal actions, state transitions, and terminal/winner checks.
   - `Env` wraps `Game` for simulation (reset, step, seeding, episode logging, match runners).
   - `Agent` depends **only** on the `Game` state/interface (never on `Env`), so agents can search cloned states freely and swap cleanly across CLI, benchmarks, and web UI.
3. **Modular customization:** Board size, cap count, cap spawning, end conditions, winner rules, move constraints, and UI themes are all pluggable via config/registries.
4. **ML without browser bloat:** Training scripts live under `src/metrason/ml/` (optional dev dependencies like `numpy`/`scikit-learn` allowed offline), and export learned weights to plain JSON. Runtime inference (`JsonLinearEval`) uses pure Python.
5. **Keep submission-only items outside the repo:** AI chat transcripts live in `../delivery/transcripts/`, never in Git.

## Directory Layout

```text
Metrason/                      # Git root (github.com/SrgtSajjad/Metrason)
├── AGENTS.md                  # Working rules & core invariants for AI agents
├── .github/
│   ├── PULL_REQUEST_TEMPLATE.md
│   └── workflows/
│       ├── ci.yml             # pytest + lint on PR/push
│       └── pages.yml          # Build & deploy web/ to GitHub Pages
├── docs/                      # Implementation docs & final report
│   ├── 01-problem-statement.md
│   ├── 02-architecture.md
│   ├── 03-game-rules-spec.md
│   ├── 04-ai-and-ml-eval.md
│   ├── 05-web-ui-and-themes.md
│   ├── backlog.md             # Seed issues, keys, dependencies & acceptance criteria
│   ├── decisions.md           # Source precedence, confirmed & open decisions
│   └── github-workflow.md     # Solo branch, milestone, label & project workflow
├── src/
│   └── metrason/
│       ├── __init__.py
│       ├── types.py           # Player, ActionType, Action, Cap, GameConfig
│       ├── state.py           # GameState (immutable/copyable half-brick arrays)
│       ├── rules/             # Pluggable rule strategies
│       │   ├── __init__.py
│       │   ├── spawning.py    # classic_random, symmetric_mirror, fixed
│       │   ├── end_conds.py   # standard + custom end-condition hooks
│       │   ├── winners.py     # standard + custom winner-rule hooks
│       │   └── filters.py     # legal-move constraint hooks
│       ├── game.py            # Game class (apply, undo, legal_actions, status)
│       ├── env.py             # Env wrapper (reset, step, render_ascii, match)
│       ├── evals/             # State evaluators (pure Python)
│       │   ├── __init__.py
│       │   ├── base.py        # Evaluator protocol
│       │   ├── features.py    # Feature extractor shared by ML & heuristics
│       │   ├── heuristic.py   # Hand-crafted baseline evaluator
│       │   └── linear_json.py # Pure-Python inference from exported JSON weights
│       ├── agents/            # Decoupled from Env
│       │   ├── __init__.py
│       │   ├── base.py        # Agent protocol
│       │   ├── random_agent.py
│       │   ├── greedy_agent.py
│       │   └── alphabeta.py   # Alpha-Beta + iterative deepening + TT + ordering
│       ├── bridge.py          # Clean JSON-friendly facade for Pyodide JS↔Python
│       └── cli.py             # Terminal demo (HvH, HvAI, AIvAI)
├── scripts/
│   ├── train_eval.py          # Self-play data gen + Ridge regression → JSON weights
│   ├── benchmark.py           # Round-robin matches & metrics report generator
│   └── build_pages.py         # Copies src/metrason/ + weights into web/py/
├── models/                    # Exported pure-JSON eval weights (e.g. ridge_v1.json)
├── web/                       # Static GitHub Pages app (Pyodide + Canvas UI)
│   ├── index.html
│   ├── styles.css
│   ├── themes.json            # Pluggable UI theme definitions
│   ├── js/
│   │   ├── app.js             # Controller, game modes (HvH, HvAI, AIvAI), loop
│   │   ├── pyodide-client.js  # Loads Pyodide & calls metrason.bridge
│   │   ├── renderer.js        # Themeable HTML5 Canvas renderer
│   │   └── themes.js          # Theme loader & CSS variable applicator
│   └── assets/                # Optional extracted sprites/backgrounds
├── tests/                     # pytest unit & integration tests
├── .github/
│   └── workflows/
│       ├── ci.yml             # pytest + lint on PR/push
│       └── pages.yml          # Build & deploy web/ to GitHub Pages
├── pyproject.toml
├── requirements-dev.txt       # pytest, ruff, numpy, scikit-learn (offline only)
└── README.md
```

## Module Dependency Direction

```text
types & state  ←  rules  ←  game  ←  env
                            ↑  ↑
                         evals  agents  ←  cli / benchmark / train_eval / bridge
                                                                          ↑
                                                                     web (Pyodide)
```

- `agents` never imports `env`.
- `game` never imports `agents`, `evals`, `env`, or any external library.
- `bridge.py` exposes stateless/session-keyed functions accepting & returning plain JSON-serializable dicts so JS integration stays thin.
