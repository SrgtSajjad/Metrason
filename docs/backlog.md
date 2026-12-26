# Backlog

Stable seed backlog for creating and tracking GitHub Issues in `SrgtSajjad/Metrason`. Each row maps directly to a milestone, track, and spec doc.

## Summary

| Key | Title | Milestone | Labels | Depends On |
| --- | --- | --- | --- | --- |
| `SETUP-01` | Repo scaffold, packaging, and CI | M1 | `type:task`, `phase:1`, `track:engine`, `priority:p0` | — |
| `ENG-01` | Core `Game` rules, state, and pluggable hooks | M1 | `type:feature`, `phase:1`, `track:engine`, `priority:p0` | `SETUP-01` |
| `ENG-02` | Simulation `Env` & ASCII renderer | M1 | `type:task`, `phase:1`, `track:engine`, `priority:p0` | `ENG-01` |
| `AI-01` | `Agent` base, `Random`, `Greedy`, and Heuristic `Eval` | M2 | `type:feature`, `phase:2`, `track:ai`, `priority:p0` | `ENG-02` |
| `AI-02` | `AlphaBetaAgent` (ID, TT, ordering, time budget) | M2 | `type:feature`, `phase:2`, `track:ai`, `priority:p0` | `AI-01` |
| `ML-01` | Self-play Ridge Regression trainer & `JsonLinearEval` | M2 | `type:feature`, `phase:2`, `track:ml`, `priority:p1` | `AI-02` |
| `EVAL-01` | Benchmarking suite & evaluation report | M3 | `type:task`, `phase:3`, `track:ml`, `priority:p0` | `ML-01` |
| `DEMO-01` | Interactive CLI demo (HvH, HvAI, AIvAI) | M3 | `type:task`, `phase:3`, `track:engine`, `priority:p0` | `AI-02` |
| `WEB-01` | Pyodide web UI, bridge, and theme system | M3 | `type:feature`, `phase:3`, `track:web`, `priority:p0` | `AI-02` |
| `REL-01` | GitHub Pages deploy, variant doc & final polish | M3 | `type:docs`, `phase:3`, `track:docs`, `priority:p0` | `EVAL-01`, `DEMO-01`, `WEB-01` |

## Acceptance Criteria

### `SETUP-01` — Repo scaffold, packaging, and CI
- **Spec:** [02-architecture.md](02-architecture.md)
- `pyproject.toml`, `requirements-dev.txt`, empty `src/metrason/` package layout, `README.md`, and `.github/workflows/ci.yml` (`pytest` + `ruff`).
- Editable install (`pip install -e .`) and CI pass cleanly.

### `ENG-01` — Core `Game` rules, state, and pluggable hooks
- **Spec:** [03-game-rules-spec.md](03-game-rules-spec.md)
- Implements `types.py`, `state.py`, `rules/` (`spawning.py`, `end_conds.py`, `winners.py`, `filters.py`), and `game.py` with O(1) masonry tracking, ref-counted cap blocking, §5.3 priority, §8 stalemate, Zobrist hashing, and `apply_move`/`undo_move`.
- All 11 test cases from the unit test matrix pass.

### `ENG-02` — Simulation `Env` & ASCII renderer
- **Spec:** [02-architecture.md](02-architecture.md), [03-game-rules-spec.md](03-game-rules-spec.md)
- Implements `env.py` (`reset`, `step`, seeded episodes, match runner, ASCII board renderer) cleanly separated from `Agent`.
- Seeded random matches replay deterministically.

### `AI-01` — `Agent` base, `Random`, `Greedy`, and Heuristic `Eval`
- **Spec:** [04-ai-and-ml-eval.md](04-ai-and-ml-eval.md)
- Implements `agents/base.py`, `random_agent.py`, `greedy_agent.py`, `evals/features.py`, and `evals/heuristic.py`.
- `Greedy(Heuristic)` decisively beats `Random` over 100 color-swapped games.

### `AI-02` — `AlphaBetaAgent` (ID, TT, ordering, time budget)
- **Spec:** [04-ai-and-ml-eval.md](04-ai-and-ml-eval.md)
- Negamax Alpha-Beta with iterative deepening, Zobrist TT, move ordering, periodic time-limit checks, and `SearchStats`.
- Beats `Greedy` consistently and respects `time_limit_ms`.

### `ML-01` — Self-play Ridge Regression trainer & `JsonLinearEval`
- **Spec:** [04-ai-and-ml-eval.md](04-ai-and-ml-eval.md)
- `scripts/train_eval.py` generates self-play data, splits by game, sweeps Ridge regularization, and exports `models/ridge_v1.json`.
- `evals/linear_json.py` loads and scores states using pure Python stdlib only.

### `EVAL-01` — Benchmarking suite & evaluation report
- **Spec:** [04-ai-and-ml-eval.md](04-ai-and-ml-eval.md)
- `scripts/benchmark.py` runs color-swapped round-robin matches + ablations (with/without Alpha-Beta, TT, ordering; Heuristic vs Ridge).
- Writes CSV/JSON logs and `docs/07-evaluation-report.md` with reproducible summary tables.

### `DEMO-01` — Interactive CLI demo (HvH, HvAI, AIvAI)
- **Spec:** [02-architecture.md](02-architecture.md)
- `src/metrason/cli.py` supports Human vs Human, Human vs AI, and AI vs AI with selectable agents, depths, and `GameConfig`.

### `WEB-01` — Pyodide web UI, bridge, and theme system
- **Spec:** [05-web-ui-and-themes.md](05-web-ui-and-themes.md)
- Implements `src/metrason/bridge.py`, `scripts/build_pages.py`, and `web/` (Pyodide client/worker, Canvas renderer, HvH/HvAI/AIvAI controls, config drawer, extensible `themes.json` starting with `classic-meadow` matching the screenshots).
- Works locally via static HTTP server with instant theme switching and non-freezing AI turns.

### `REL-01` — GitHub Pages deploy, variant doc & final polish
- **Spec:** [01-problem-statement.md](01-problem-statement.md), [05-web-ui-and-themes.md](05-web-ui-and-themes.md)
- Adds `.github/workflows/pages.yml`, finalizes `README.md` with live Pages link and setup instructions, documents chosen variant preset (if finalized), and verifies `../delivery/README.md` checklist (outside repo).
