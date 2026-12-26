# Metrason

Pure-Python implementation of the **Metrason** two-player masonry strategy game with Alpha-Beta search, offline-trained ML evaluation (Ridge Regression exported to JSON), a CLI demo, and a planned playable Pyodide + HTML5 Canvas web app on GitHub Pages.

## Design Highlights

- **Pure-Python core (`src/metrason/`):** Standard library only, so the same engine and agents run in CLI, tests, benchmarks, and Pyodide in the browser.
- **Strict decoupling:** `Game` owns all rules and transitions; `Env` wraps `Game` for episodes/benchmarks; `Agent` depends only on `Game` / `GameState`.
- **Modular configuration:** Ground width (`span = 15` default per PDF text), `ncaps`, cap spawning, end conditions, winner rules, move filters, and UI themes (`themes.json`) are all pluggable.

## Development Setup

```bash
pip install -e .
pip install -r requirements-dev.txt
```

Run checks:

```bash
ruff check .
pytest
```

## Documentation

- [Problem Statement](docs/01-problem-statement.md)
- [Architecture & Repo Layout](docs/02-architecture.md)
- [Game Rules & State Spec](docs/03-game-rules-spec.md)
- [AI Agents, ML Eval & Metrics](docs/04-ai-and-ml-eval.md)
- [Web UI & Theme System](docs/05-web-ui-and-themes.md)
- [Backlog](docs/backlog.md) · [Decisions](docs/decisions.md) · [GitHub Workflow](docs/github-workflow.md)

## Status

Currently scaffolding **M1 — Core Engine & Rules**. A live GitHub Pages link will be added in `REL-01`.
