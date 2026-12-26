# 05 — Web UI (Pyodide / GitHub Pages) & Theme System

## 1. Deployment Architecture

GitHub Pages serves `web/` as a static site. No backend server is required:

1. `scripts/build_pages.py` packages `src/metrason/` (pure Python) + `models/ridge_v1.json` into `web/py/` (as a zip/bundle or plain files).
2. On page load, `pyodide-client.js` loads Pyodide from CDN, mounts `web/py/`, and imports `metrason.bridge`.
3. Every user click or AI step calls `metrason.bridge` and gets back a plain JSON state snapshot (bricks, caps, legal moves, reserves, turn, status, search stats).
4. `renderer.js` draws the board smoothly on an HTML5 `<canvas>` using the active theme.

> **Responsiveness tip:** Run AI search asynchronously (either in a **Web Worker** running Pyodide — preferred so animations never freeze — or yielding between turns via `setTimeout` + `time_limit_ms`).

## 2. Supported Game Modes

All three modes work seamlessly in the browser (and CLI):

- **Human vs Human** — Local hot-seat play with legal-slot highlighting and cap interaction.
- **Human vs AI** — Pick human color (Orange / Rose / Random), opponent agent (`Random`, `Greedy`, `AlphaBeta + Heuristic`, `AlphaBeta + ML Ridge`), and difficulty (`depth` / `time budget`).
- **AI vs AI** — Pick both agents independently, with **Play / Pause / Step** controls, adjustable move delay, and live search telemetry (depth, nodes, eval score, ms/move).

## 3. Interaction Design

- **Hover & legal move preview:** Shows translucent brick ghost at legal slots under cursor; distinguishes normal brick vs brick-with-cap.
- **Turn action toggle:**
  - Click an empty legal slot → `PLACE_BRICK` (or `PLACE_BRICK_WITH_CAP` if "Attach Reserve Cap" toggle is active).
  - Click one of your `ON_WALL` caps → `RETRIEVE_CAP` (moves to your reserve).
- **Fringe caps:** Rendered cleanly on left/right margins aligned to their target row with a subtle horizontal guide line on hover.
- **Stalemate notice:** Clearly highlights when a player has no legal brick placements and must retrieve a cap.
- **Config drawer:** Choose `span`, `ncaps`, cap spawn strategy (`classic_random` / `symmetric_mirror`), seed (for replayable games!), and active UI theme.

## 4. Themeable UI System (`web/themes.json`)

Everything visual—page CSS variables, sky/ground gradients, brick fills/borders/textures, cap styles, highlight colors, typography, and optional image sprites—is driven by `themes.json`. Adding a new theme requires **zero code changes**:

```json
{
  "id": "classic-meadow",
  "name": "Classic Meadow",
  "css": {
    "--bg-page": "#eaf4fc",
    "--panel-bg": "rgba(255, 255, 255, 0.9)",
    "--text": "#1f2937",
    "--accent": "#f97316"
  },
  "canvas": {
    "skyTop": "#3b9eff",
    "skyBottom": "#bce3ff",
    "ground": "#69b34c",
    "groundLine": "#477a32",
    "orangeBrick": "#f58220",
    "roseBrick": "#e05a87",
    "capOrange": "#fcc179",
    "capRose": "#e7c1cd",
    "capFree": "#e5e7eb",
    "legalHint": "rgba(255, 255, 255, 0.45)",
    "blockedHint": "rgba(239, 68, 68, 0.25)"
  },
  "assets": null
}
```

### Planned Built-in Themes
1. **`classic-meadow`** — Inspired by the Construct 3 reference (bright sky, green meadow, orange & rose bricks). Optional extracted image assets from `Metrason_pr.c3p` if desired.
2. **`blueprint-dark`** — High-contrast slate/indigo dark mode with crisp neon-amber & magenta bricks and technical grid lines.
3. **`sandstone-dusk`** — Warm desert/sunset palette with terracotta & dusty-plum bricks.

`themes.js` persists the user's selected theme in `localStorage` and switches both CSS variables and Canvas styling instantly without resetting the match.
