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
| Delivery transcripts kept outside Git | `../delivery/transcripts/` holds full AI chat logs so the public repo stays clean. |

## Open Decisions (Revisit Anytime Before Freezing Final Variant)

| Topic | Working Default | Note |
| --- | --- | --- |
| Ground width (`span`) | `13` (matches C3P & PDF p.4 screenshot) | PDF text mentions `15`. Configurable in `GameConfig`; decide final official baseline for the report. |
| Proposed custom variant | Not locked in yet | Keep all 5 variant axes modular (`span`/`ncaps`, spawn rule, end condition, winner rule, move filter); lock one preset before final benchmark & report. |
| UI themes | `classic-meadow`, `blueprint-dark`, `sandstone-dusk` | Pure Canvas first; optionally extract sprite/sky assets from `Metrason_pr.c3p` if desired. |
| ML bootstrapping (`v2`) | Single generation (`ridge_v1.json`) | Optionally run a second self-play generation with `ridge_v1` if time allows and compare in the report. |
| Repetition / retrieval loop cap | `max_consecutive_retrievals = 20`, 3-fold draw guard | Prevents infinite cap-retrieval loops; configurable via `GameConfig`. |
