# Working on Metrason

Read the relevant spec doc and the assigned issue's acceptance criteria before coding. When documents disagree, follow [source precedence and decisions](docs/decisions.md). This is a **solo** course project, so keep the process lightweight while protecting correctness and clean structure.

## Invariants

- **Pure-Python core:** Keep `src/metrason/` stdlib-only and deterministic for a fixed seed and action sequence so the exact same code runs in CLI, tests, benchmarks, and **Pyodide** on GitHub Pages.
- **Strict decoupling:** `Game` owns all rules, legal actions, state transitions, cap blocking, capture priority, and terminal/winner checks. `Env` wraps `Game` for simulation/episodes. `Agent` depends **only** on `Game` / `GameState`—never on `Env`.
- **Rule fidelity:** Enforce PDF §5.3 capture priority (in-pyramid cap beats fringe cap on the same row), PDF §7 blocking (reference-counted half-slots), and PDF §8 stalemate/win rules. Do not copy unguarded prototype bugs from `Metrason_pr.c3p`.
- **Modular variants & themes:** Keep `span`, `ncaps`, cap spawning, end conditions, winner rules, move filters, and UI themes configurable via `GameConfig` / registries / `themes.json`.
- **Zero heavy runtime ML deps:** Train models offline in `scripts/` (optional `numpy`/`scikit-learn` allowed), export plain JSON weights to `models/`, and run pure-Python inference via `JsonLinearEval`.
- **No submission-only transcripts in Git:** Keep full AI chat transcripts and private delivery artifacts outside this repository (in `../delivery/transcripts/`).

## Quick Prompts

| Prompt | What to do |
| --- | --- |
| "Do my next Metrason task" | Pick the next unblocked open issue (or top row in `docs/backlog.md`), branch `task/<n>-<slug>`, implement + test, and report results + PR/commit info. |
| "Review PR #N" | Check the diff, acceptance criteria, edge cases, and `pytest` results. |
| "Run the benchmark & update report" | Run `scripts/benchmark.py`, save outputs, and update `docs/07-evaluation-report.md`. |

## Taking the Next Task

1. Pick an unblocked issue from [docs/backlog.md](docs/backlog.md) (or the GitHub Project board) and check its linked spec doc.
2. Work on a short-lived branch `task/<issue-number>-<short-slug>` (see [docs/github-workflow.md](docs/github-workflow.md)).
3. Implement the scope, add/update tests in `tests/`, and run `pytest` (and `ruff` if configured).
4. Record what changed, which checks ran and passed, and any open decision in the PR/commit summary. Update `docs/decisions.md` whenever an open rule or design choice is settled.
