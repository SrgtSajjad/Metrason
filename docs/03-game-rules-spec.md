# 03 — Game Rules & State Representation Spec

## 1. Coordinate System

Using `span = S` (default `15`), we use a clean **0-indexed half-brick slot** grid (equivalent to C3P's `balla`/`bond` system, without pixel offsets):

- Half-brick slots: `j ∈ {0, 1, ..., 2S - 1}`.
- Brick coordinates inside the potential pyramid:
  - `0 <= row < S`
  - `0 <= col < S - row`
  - Left half-brick slot: `j = row + 2 * col` (occupies slots `j` and `j + 1`).
  - Inverse: `col = (j - row) // 2` (exact integer).
- **Fringe (marginal) caps** (outside the potential pyramid):
  - `0 <= row < S` with `side ∈ {"left", "right"}` (not tied to a specific `col` until captured).

### Core Arrays in `GameState`

| Field | Type | Meaning |
|---|---|---|
| `height` | `list[int]` length `2S` | Current exposed row height at half-slot `j`. Starts at all `0`. |
| `bond` | `list[int]` length `2S` | Partner half-slot paired with `j` to hold a brick. Starts as `bond[2k] = 2k+1, bond[2k+1] = 2k`. |
| `blocked` | `list[int]` length `2S` | **Reference count** of active caps blocking slot `j` (starts at all `0`). |
| `bricks` | `dict[tuple[int,int], int]` | Maps `(row, col) -> owner` (`0` = Orange, `1` = Rose). |
| `row_counts` | `list[list[int]]` length `S` | `[orange_count, rose_count]` per row for O(1) highest-row leader checks. |
| `max_row` | `int` | Highest occupied row (`-1` if empty). |
| `caps` | `list[Cap]` | List of `ncaps` caps (see below). |
| `reserve` | `list[int]` length `2` | Number of captured caps held in reserve by player `0` and `1`. |
| `turn` | `int` | Active player (`0` or `1`). |
| `consecutive_retrievals` | `int` | Tracks consecutive cap-retrieval turns (for optional cycle guard). |
| `history_hashes` | `dict[int, int]` | Optional Zobrist repetition counter. |
| `status` | `GameStatus` | `ONGOING`, `WIN_ORANGE`, `WIN_ROSE`, or `DRAW`. |
| `end_reason` | `str | None` | `"all_caps"`, `"stalemate_win"`, `"stalemate_draw"`, `"repetition"`, or custom hook label. |

### `Cap` Representation

Each cap has a unique `cap_id: int` and status:
- `owner: int` (`-1` = free, `0` = Orange, `1` = Rose)
- `location: CapLocation`:
  - `FREE_IN_PYRAMID` at `(row, col)`
  - `FREE_FRINGE` at `(row, side)` where `side ∈ {"left", "right"}`
  - `ON_WALL` at `(row, col)` (implies `owner ∈ {0, 1}`)
  - `IN_RESERVE` (implies `owner ∈ {0, 1}`)

## 2. Placement Legality & Updates (O(1))

### Placing a brick at `(row, col)` (slot `j = row + 2 * col`)
Legal iff **all** hold:
1. `0 <= j < 2S - 1`
2. `bond[j] == j + 1` (so `(j, j+1)` are currently paired)
3. `height[j] == height[j + 1] == row`
4. `blocked[j] == 0 and blocked[j + 1] == 0`
5. Passes all active `MoveFilter` hooks in `GameConfig`.

> **Why `blocked` is a reference count (not a boolean):** Two caps at different heights can overlap on a shared half-slot (e.g., cap on `(row=0, j=0,1)` blocks `[0,1,2]`, cap on `(row=1, j=3,4)` blocks `[2,3,4,5]`). Reference counting guarantees retrieving one cap never falsely unblocks a slot still covered by the other.

> **Why blocking `j-1..j+2` is exact for all rows:** Placing a brick on `(j, j+1)` at `row >= 1` requires bricks already occupying `(j-1, j)` and `(j+1, j+2)` at `row - 1`, so `height[j-1] >= row` and `height[j+2] >= row` always hold. Thus any future brick touching `j-1` or `j+2` is at `>= row`.

### Applying `PLACE_BRICK(row, col)`
1. `height[j] += 1`, `height[j + 1] += 1`.
2. Re-pair outer halves: `bond[j] = j - 1`, `bond[j + 1] = j + 2`.
3. Record `bricks[(row, col)] = turn`; increment `row_counts[row][turn]`; update `max_row = max(max_row, row)`.
4. **Cap capture (enforcing PDF §5.3 priority):**
   - If a `FREE_IN_PYRAMID` cap exists at exact `(row, col)`: capture it (move to `ON_WALL`, `owner = turn`, increment `blocked[k]` for `k in range(max(0, j-1), min(2S, j+3))`).
   - **Else** if a `FREE_FRINGE` cap exists on `row`: capture one (deterministic order by smallest `cap_id` if multiple fringe caps share a row), set its `(row, col)`, move to `ON_WALL`, `owner = turn`, and increment `blocked[k]`.
5. Reset `consecutive_retrievals = 0`.
6. Flip `turn = 1 - turn`, then evaluate end conditions.

### Applying `RETRIEVE_CAP(cap_id)`
Legal iff cap exists, `cap.owner == turn`, `cap.location == ON_WALL`, and passes `MoveFilter` hooks.
1. Set `cap.location = IN_RESERVE`; increment `reserve[turn]`.
2. Decrement `blocked[k]` for `k in range(max(0, j-1), min(2S, j+3))` (leaving the brick untouched).
3. Increment `consecutive_retrievals`.
4. Flip `turn = 1 - turn`, then evaluate end conditions.

### Applying `PLACE_BRICK_WITH_CAP(row, col)`
Legal iff:
1. `reserve[turn] > 0`.
2. Brick placement at `(row, col)` is legal.
3. Placing a brick at `(row, col)` would **not** trigger a free cap capture (neither `FREE_IN_PYRAMID` at `(row, col)` nor `FREE_FRINGE` on `row`), preserving "at most one cap per brick".
4. Passes `MoveFilter` hooks.

Effect:
1. Perform brick placement steps 1–3.
2. Pick one cap with `owner == turn` and `location == IN_RESERVE`; place it `ON_WALL` at `(row, col)`; decrement `reserve[turn]`; increment `blocked[k]`.
3. Reset `consecutive_retrievals = 0`.
4. Flip `turn = 1 - turn`, then evaluate end conditions.

## 3. End Conditions & Winner Resolution (PDF §8–§9)

Run `evaluate_terminal(state)` after every move (and at start if desired):

1. **Custom `EndCondition` hooks** (if configured).
2. **All caps owned:** If `count(cap.owner == p) == ncaps` for `p ∈ {0, 1}` → game ends, winner is `p` (`end_reason = "all_caps"`).
3. **Optional repetition / retrieval-loop guard:** If `max_consecutive_retrievals` exceeded or position repeats `>= 3` times → `DRAW` (`end_reason = "repetition"`).
4. **No legal brick placement for active `turn`:**
   - Compute `row_leader(state)`: if `max_row < 0` → `None`; else check `row_counts[max_row]`:
     - `[>0, 0]` → `0` (Orange)
     - `[0, >0]` → `1` (Rose)
     - `[>0, >0]` → `"tie"`
   - If `row_leader == turn` → game ends immediately, winner is `turn` (`end_reason = "stalemate_win"`).
   - Else if active player has any legal `RETRIEVE_CAP` move → game continues (`ONGOING`), player may only retrieve a cap on this turn.
   - Else (no legal brick moves and no retrievable cap) → game ends; winner is `row_leader` (`WIN_ORANGE`, `WIN_ROSE`, or `DRAW` if `"tie"`).

Note: `legal_actions(state)` returns the exact legal actions obeying step 4 (so if `status != ONGOING`, it returns `[]`).

## 4. Reversible `apply_move` / `undo_move`

To make Alpha-Beta search fast in pure Python (and Pyodide), `Game` must implement both:
- `apply_move(state, action) -> UndoToken` (mutates in place, records minimal undo info)
- `undo_move(state, token) -> None` (restores exact prior state, including `status`, `end_reason`, `max_row`, `cap` state, `bond`, `height`, `blocked`, Zobrist hash)

Tests must verify round-trip equivalence: `apply_move` followed by `undo_move` matches a deep copy across random playouts.

## 5. `GameConfig` & Pluggable Rule Hooks

```python
@dataclass(frozen=True)
class GameConfig:
    span: int = 15
    ncaps: int = 3
    cap_spawn: str = "classic_random"        # "classic_random" | "symmetric_mirror" | "fixed"
    fixed_caps: tuple[tuple[int, int], ...] = ()
    max_consecutive_retrievals: int = 20     # safety guard; None to disable
    allow_repetition_draw: bool = True
    move_filters: tuple[str, ...] = ("no_cap_on_ground",)
    end_conditions: tuple[str, ...] = ()
    winner_rule: str = "caps_tiebreak"
```

### Default Spawn Strategies (`rules/spawning.py`)
- `classic_random`: Mirrors `Metrason_pr.c3p` — rejection-sample `row ~ U(0, span)`, `col ~ U(0, span) - span/2`, accept with probability `1 / (|col| + |row - span/3| + 1)`, map out-of-bounds to `FREE_FRINGE`, enforce unique `(row, col)` (allow multiple fringe caps on same row only if intended — default: unique `(row, side)` or `(row, col)`).
- `symmetric_mirror`: Places caps symmetrically around the pyramid centerline (for odd `ncaps`, one on the center axis and pairs mirrored left/right).
- `fixed`: Uses `config.fixed_caps` for reproducible unit tests and benchmarks.

## 6. Essential Unit Test Matrix

1. Initial state geometry (`2S` slots, valid `bond` pairs, `S` ground moves).
2. Pyramid stacking & `bond` updates across multiple rows up to apex.
3. Cap blocking prevents left, right, and upper-supported placements.
4. Overlapping caps reference counting (placing two caps sharing a slot, removing one keeps slot blocked).
5. In-pyramid cap capture vs. fringe cap capture.
6. PDF §5.3 priority: brick on in-pyramid cap does **not** capture fringe cap on same row.
7. `PLACE_BRICK_WITH_CAP` forbidden when landing on a free cap or fringe row.
8. Immediate win upon owning all `ncaps` caps.
9. Stalemate: leader wins immediately; non-leader with placed cap continues; non-leader without cap loses (or draws on tie).
10. `apply_move` + `undo_move` exact restoration over 200+ random games.
11. Zobrist hash consistency after `apply_move` / `undo_move` and transposition matches.
