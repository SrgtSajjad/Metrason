# GitHub Workflow (Solo Edition)

A streamlined version of the structured issue/branch/milestone workflow, tuned for a **solo** project (no teammate review gates or release-backmerge ceremony).

## Source of Truth

- **Repository:** `https://github.com/SrgtSajjad/Metrason`
- **GitHub Project:** `Metrason` (private or public user project linked to the repo)
- **Board columns:** `Backlog` → `Ready` → `In Progress` → `In Review` → `Done`
- **Single source:** Every task lives once as a GitHub Issue with a stable key from [backlog.md](backlog.md).

## Labels

| Group | Labels |
| --- | --- |
| Type | `type:feature`, `type:task`, `type:docs`, `type:bug` |
| Phase | `phase:1`, `phase:2`, `phase:3` |
| Track | `track:engine`, `track:ai`, `track:ml`, `track:web`, `track:docs` |
| Priority | `priority:p0`, `priority:p1`, `priority:p2` |

## Branches & Merges

- `main` — default branch, always runnable & tested (GitHub Pages builds from here).
- `task/<issue-number>-<short-slug>` — short-lived branch per issue (e.g. `task/2-core-game-rules`).
- Open a PR into `main` referencing `Closes #N` (or `Task #N`) and squash-merge once CI checks pass. Direct fast-forward commits are fine for tiny doc typos.

## Milestones & Tags

| Milestone | Tag | Gate |
| --- | --- | --- |
| M1 — Core Engine & Rules | `v0.1.0` | `Game`, modular rules, `Env`, and full unit test matrix green in CI |
| M2 — AI Search & ML Eval | `v0.2.0` | `Random`, `Greedy`, `AlphaBeta` (TT + ordering + ID), and trained `ridge_v1.json` |
| M3 — Demos, Web App & Report | `v1.0.0` | CLI demo, live Pyodide GitHub Pages (HvH/HvAI/AIvAI + themes), benchmark report & final README |

After finishing each milestone, tag the verified `main` commit (`git tag -a v0.X.0 -m "..." && git push origin v0.X.0`) and publish a short GitHub Release linking the milestone and key artifacts.

## Setup Order (Once `gh` Is Logged In)

1. Push initial docs + `AGENTS.md` + `.gitignore` to `main`.
2. Create labels, milestones (`M1`–`M3`), and issues from [backlog.md](backlog.md).
3. Create the GitHub Project board with `Backlog`, `Ready`, `In Progress`, `In Review`, `Done` and add all issues.
4. Execute one issue at a time on `task/<n>-<slug>` branches until `v1.0.0`.
