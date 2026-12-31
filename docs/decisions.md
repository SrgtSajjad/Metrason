# Source Precedence & Decisions

## Source Precedence

When sources disagree, follow this order:

1. **Confirmed user decisions** recorded in this file.
2. **`Project Specificatations/Metrason.pdf`** (official problem statement & rules, stored outside the repo).
3. **`Project Specificatations/Note.txt`** (deliverables checklist & suggested variant axes, stored outside the repo).
4. **`Project Specificatations/Metrason_pr.c3p`** (Construct 3 reference prototype — authoritative for exact visual feel and classic cap-spawn distribution, **not** for missing end-game/priority checks).

## Confirmed Architecture Decisions

| Decision | Reason & Testable Consequence |
| --- | --- |
| Pure-Python stdlib core (`src/metrason/`) | One codebase runs identically in CLI, tests, benchmarks, and Pyodide on GitHub Pages. |
| Decoupled `Game` / `Env` / `Agent` | Matches `Note.txt`; agents can clone/undo states directly during Alpha-Beta without touching `Env`. |
| 0-indexed half-brick `height` / `bond` / ref-counted `blocked` | Mirrors C3P's O(1) masonry structure cleanly, fixes overlapping-cap unblock bugs, and enables fast `apply_move`/`undo_move`. |
| Modular rule & variant hooks in `GameConfig` | `span`, `ncaps`, cap spawning, end conditions, winner rules, and move filters can be swapped without rewriting `Game`. |
| Ridge Regression ML `Eval` exported to JSON | Simple, fast, interpretable, satisfies ML `Eval` deliverable, and runs in pure Python inside Pyodide. |
| Pyodide + HTML5 Canvas + `themes.json` for GitHub Pages | Runs the real Python AI in the browser with no backend; supports HvH, HvAI, and AIvAI plus instant theme switching. |
| Ground width (`span = 15`) | Follows official PDF text precedence over C3P/screenshot (`13`). Configurable in `GameConfig`. |
| Proposed variant (*Grounded Metrason*) | Locks `span=15`, `ncaps=3`, `cap_spawn="classic_random"` (not `symmetric_mirror`), `winner_rule="caps_tiebreak"`, `move_filters=("no_cap_on_ground",)`, plus loop guards (`max_consecutive_retrievals=20`, 3-fold draw). |
| UI themes via `themes.json` | Pluggable with zero code changes; ships with illustrated `classic-meadow` (C3P sprites) and `victorian-london` (1900s London + glossy black top hats). |
| Delivery transcripts kept outside Git | `../delivery/transcripts/` holds full AI chat logs so the public repo stays clean. |

## Open Decisions (Optional Post-Submission Experiments)

| Topic | Working Default | Note |
| --- | --- | --- |
| ML bootstrapping (`v2`) | Single generation (`ridge_v1.json`) | Trainer supports `--bootstrap-from models/ridge_v1.json` for optional future comparison. |
| Additional themes | `classic-meadow`, `victorian-london` | Add more themes directly in `web/themes.json` anytime with no renderer changes. |
