# 04 — AI Agents, ML Evaluation & Metrics

## 1. Agent Interface (Decoupled from `Env`)

All agents inherit/implement a minimal interface taking `(game: Game, state: GameState)` and returning `(action: Action, stats: SearchStats)`:

- `RandomAgent(seed)` — Uniform random legal move.
- `GreedyAgent(evaluator)` — Picks the 1-ply move maximizing `evaluator.evaluate(state, perspective)`.
- `AlphaBetaAgent(evaluator, max_depth, time_limit_ms=None, use_tt=True, use_ordering=True)`:
  - Negamax formulation with Alpha-Beta pruning.
  - **Iterative deepening** from depth `1..max_depth` (stops early if `time_limit_ms` expires, always returning the best completed depth).
  - **Transposition Table (TT)** keyed by incremental **Zobrist hash** (stores `EXACT`, `LOWER`, `UPPER`, `depth`, `best_move`).
  - **Move ordering:** TT best move → winning/cap-capturing moves → `PLACE_BRICK_WITH_CAP` near high rows → highest-row brick placements → other brick placements → cap retrievals.
  - **Terminal scores:** Exact win `+(WIN_SCORE - ply)` / loss `-(WIN_SCORE - ply)` (prefers faster wins and slower losses); draw `0`.
  - **Browser-safe execution:** `time_limit_ms` check runs every `N` nodes (e.g., 1024) so Pyodide stays responsive.

## 2. Shared Feature Vector (`evals/features.py`)

Both the hand-crafted heuristic and the ML model share the **exact same feature extractor**, computed from the active/perspective player's viewpoint (anti-symmetric: `f(s, 0) = -f(s, 1)` where appropriate):

| # | Feature | Description |
|---|---|---|
| 0 | `cap_owned_diff` | `(owned[me] - owned[opp]) / ncaps` |
| 1 | `cap_on_wall_diff` | `(on_wall[me] - on_wall[opp]) / ncaps` |
| 2 | `cap_reserve_diff` | `(reserve[me] - reserve[opp]) / ncaps` |
| 3 | `top_row_diff` | Difference in bricks owned on `max_row` (normalized) |
| 4 | `top_row_is_pure_mine` | `+1` if only my bricks on `max_row`, `-1` if only opp, `0` if tie/empty |
| 5 | `second_row_diff` | Brick count difference on `max_row - 1` |
| 6 | `weighted_height_diff` | `sum((r + 1) * (cnt[r][me] - cnt[r][opp]))` normalized |
| 7 | `next_row_cap_threat` | Free in-pyramid caps immediately reachable in 1 move (diff/advantage) |
| 8 | `fringe_cap_reach` | Free fringe caps on rows with legal moves right now |
| 9 | `mobility_diff` | `(legal_brick_moves_me - ...)`: approximated or exact slot availability |
| 10 | `blocking_pressure` | Count of half-slots blocked by my caps vs opp's caps |
| 11 | `highest_brick_diff` | `(max_brick_row[me] - max_brick_row[opp]) / span` |

*(Keep features simple, fast to compute in pure Python, and zero-dependency.)*

### Hand-Crafted Baseline (`HeuristicEval`)
A linear combination of the above features with sensible hand-tuned weights (e.g., high weight on `cap_owned_diff`, `top_row_is_pure_mine`, `top_row_diff`, and immediate cap capture threats). Used both as a strong initial opponent and as the baseline to beat in the evaluation report.

## 3. Beginner-Friendly ML Evaluation Pipeline (`scripts/train_eval.py`)

We use **Ridge Regression (L2-regularized linear model)** trained on self-play game outcomes — simple to understand, fast on CPU (trains in seconds/minutes), interpretable weights, and exports cleanly to JSON for Pyodide.

### How Training Works (Step by Step)
1. **Generate self-play games:**
   - Play `N` games (e.g., 500–2000) using a mix of `AlphaBetaAgent(depth=2..3, heuristic)` + small ε-greedy/randomness (to diversify positions) across varied random/symmetric cap spawns.
   - Save `(feature_vector, target_value)` for sampled mid-game states.
   - **Target label `y ∈ [-1, +1]`:** Final game outcome from that state's perspective (`+1` win, `0` draw, `-1` loss), optionally blended with a shallow search score (`alpha * outcome + (1 - alpha) * tanh(search_score)`).
2. **Fit Ridge Regression:**
   - Split games (not individual states, to avoid leakage!) into 80% train / 20% validation.
   - Sweep regularization `lambda` (e.g., `0.1, 1.0, 10.0, 100.0`) using `scikit-learn` (or closed-form numpy `(X^T X + λI)^{-1} X^T y`).
   - Check validation MSE, sign accuracy, and per-feature weight sanity.
3. **Export to JSON (`models/ridge_v1.json`):**
   ```json
   {
     "version": 1,
     "model": "ridge_linear",
     "feature_names": ["cap_owned_diff", "..."],
     "weights": [12.4, "..."],
     "bias": 0.0,
     "scale": 10.0,
     "metadata": { "train_games": 1000, "val_mse": 0.34, "alpha": 10.0 }
   }
   ```
4. **Pure-Python runtime (`JsonLinearEval`):**
   - Loads the JSON file (works from disk locally and via `fetch`/embedded asset in Pyodide).
   - Evaluates with a single dot product — zero `numpy`/`scikit-learn` dependency!
5. **Optional Iteration (Bootstrapping):**
   - Repeat one generation using `AlphaBetaAgent(JsonLinearEval_v1)` to generate higher-quality games → train `ridge_v2.json` and compare head-to-head.

## 4. Evaluation & Performance Metrics (`scripts/benchmark.py`)

Run controlled round-robin tournaments with **color-swapped pairs on identical cap spawns** (reduces first-player & RNG bias):

- **Agents compared:** `Random`, `Greedy(Heuristic)`, `AlphaBeta(Heuristic, d=2/3/4)`, `AlphaBeta(Ridge_v1, d=2/3/4)`.
- **Metrics recorded:**
  - Win / Loss / Draw rates (overall and as First vs Second player)
  - Win-reason breakdown (`all_caps`, `stalemate_win`, `stalemate_draw`, `repetition`)
  - Avg game length (plies)
  - Avg search time per move (ms)
  - Avg nodes visited & effective branching factor
  - Pruning efficiency (with vs without Alpha-Beta / move ordering / TT)
  - Avg completed iterative-deepening depth (under time budget)
- Outputs JSON/CSV raw logs + a formatted Markdown summary table ready for `docs/07-evaluation-report.md`.
