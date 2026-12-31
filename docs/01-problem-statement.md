# 01 — Problem Statement

## 1. Original Game (Metrason)

Metrason is a two-player, turn-based, deterministic (after random initial cap placement), perfect-information competitive game.

- **Players:** Player 0 (`ORANGE`) and Player 1 (`ROSE`), each with an unlimited supply of bricks.
- **Board:** A horizontal ground line wide enough for `span` bricks side by side. Bricks are stacked in staggered masonry layers forming a potential pyramid of height `span`.
- **Caps:** `ncaps` (default `3`) unowned caps start floating at random coordinates in the sky. Each cap can sit on at most one brick.
- **Turns:** On each turn, the active player performs exactly **one** of:
  1. Place a new brick on a legal slot.
  2. Retrieve one of their own caps currently sitting on the wall into their personal reserve (leaving the brick beneath it in place).
  3. Place a new brick together with one cap from their reserve resting on top of that new brick.
- **Cap Capture:**
  - *In-pyramid free cap:* Captured when a brick is placed at the exact `(row, col)` of the cap.
  - *Marginal (fringe) free cap:* A cap placed outside the potential pyramid is captured by the first brick placed anywhere on the same `row`.
  - *Priority rule (PDF §5.3):* If a brick lands directly on an in-pyramid free cap and a fringe cap is also on the same row, only the in-pyramid cap is captured; the fringe cap remains free.
- **Cap Blocking Effect (PDF §7):** While any cap rests on a brick, no brick may be placed immediately to its left or right on the same row (which also prevents that brick from supporting a brick on the row above).
- **End Conditions & Winner (PDF §8–§9):**
  1. **Cap Victory:** The instant a player owns all `ncaps` caps, the game ends and that player wins.
  2. **No Legal Brick Placement:** If the active player cannot legally place a new brick:
     - If the active player currently **wins** on the highest occupied row (all bricks in the highest row belong to them), the game ends immediately and they win.
     - Otherwise, if they have a placed cap on the wall, they may continue by retrieving one of their caps; play proceeds to the opponent and legality is re-checked.
     - If they have no placed cap to retrieve, the game ends and the highest occupied row decides the winner (only Orange → Orange wins; only Rose → Rose wins; both colors → Draw).

### Notes & Discrepancies vs. Construct 3 Reference (`Metrason_pr.c3p`)

| Item | `Metrason.pdf` | `Metrason_pr.c3p` | Our Default |
|---|---|---|---|
| Ground width (`span`) | Text says `15` (p.4 screenshot shows `13`) | `span = 13` | `15` (follows PDF text), configurable via `GameConfig` |
| End-game / stalemate check | Full rule in §8–§9 | Not implemented | Fully implemented per PDF |
| §5.3 capture priority | In-pyramid beats fringe cap | Not guarded | Fully implemented per PDF |
| Cap spawn distribution | "Random coordinates" | Rejection sampling biased near `(row=span/3, col=0)` | Replicated as `"classic_random"` spawn strategy |

## 2. Proposed Variant — *Grounded Metrason*

Our finalized custom variant keeps the official board geometry (`span = 15`, `ncaps = 3`) and random initial spawn (`classic_random` — **not** `symmetric_mirror`), while adding three targeted rules that reduce cheap ground-row cap grabs and resolve stalemate ties more decisively:

| Axis | Classic Metrason | Proposed Variant (*Grounded Metrason*) |
|---|---|---|
| Ground width & caps | `span = 15`, `ncaps = 3` | `span = 15`, `ncaps = 3` |
| Initial cap placement | `classic_random` | `classic_random` |
| Move constraint (`move_filters`) | None | `("no_cap_on_ground",)` — no caps spawn on row 0, and reserve caps cannot be placed on row 0 |
| Winner rule (`winner_rule`) | `standard` (highest row exclusive owner; mixed = Draw) | `caps_tiebreak` (highest row leader, breaking mixed-row ties by total caps owned) |
| Safety loop guards | — | `max_consecutive_retrievals = 20`, 3-fold position repetition draw |

```bash
# Play the proposed variant in CLI
metrason --mode hvai --span 15 --ncaps 3 --spawn classic_random --winner-rule caps_tiebreak --filter no_cap_on_ground
```

Every rule axis remains modular in `GameConfig` / `src/metrason/rules/` (including optional `symmetric_mirror` spawning and custom hook registration) so additional presets can be compared without modifying `Game`.

### Observed Impact vs. Classic (40 Color-Swapped Games, `span = 15`)
With `AB(Ridge_v1, d=2)` vs `AB(Heuristic, d=2)` (full table in [07-evaluation-report.md](07-evaluation-report.md)):
- `all_caps` victories increased from **`17.5%`** (7/40) to **`30.0%`** (12/40) as cap battles shifted upward into the pyramid instead of resolving immediately on row 0.
- Average game length stayed nearly identical (**`84.4`** vs **`85.4`** plies).
- `AB(Ridge_v1, d=2)` won **`85.0%`** (34–6–0) under the proposed rules vs **`80.0%`** (32–8–0) under classic rules.
