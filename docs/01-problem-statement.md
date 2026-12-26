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

## 2. Proposed Variant (Modular & Configurable)

No single custom variant is locked in yet. Instead, every suggested modification axis from the assignment is isolated behind clean config/strategy hooks so variants can be toggled, compared, and benchmarked without rewriting the core engine:

1. **Board size & cap count:** `span` and `ncaps` in `GameConfig`.
2. **Initial cap placement rule:** Pluggable `CapSpawnStrategy` (e.g., `"classic_random"`, `"symmetric_mirror"`, `"fixed_list"`, or custom functions).
3. **Additional end conditions:** Pluggable `EndCondition` hooks (run alongside or replacing defaults, plus cycle/repetition safety guard).
4. **Additional winner rules:** Pluggable `WinnerRule` hook (e.g., tie-break by caps owned or total bricks on top 2 rows).
5. **Extra legal-move constraints:** Pluggable `MoveFilter` hooks (e.g., forbid placing cap with brick on ground row, cooldown on retrieving a just-placed cap, etc.).

Once a final variant is picked, record it here as a named preset (e.g., `presets/variant_a.py` or JSON config) and compare it against `classic` in the evaluation report.
