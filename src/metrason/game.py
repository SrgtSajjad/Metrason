"""Core Metrason game rules engine (pure Python stdlib, zero Env dependency)."""

from __future__ import annotations

import random

from metrason.rules.end_conds import EndConditionFn, resolve_end_conditions
from metrason.rules.filters import MoveFilterFn, resolve_move_filters
from metrason.rules.spawning import spawn_caps
from metrason.rules.winners import WinnerRuleFn, resolve_winner_rule
from metrason.state import GameState, UndoToken
from metrason.types import (
    Action,
    ActionType,
    Cap,
    CapLocation,
    GameConfig,
    GameStatus,
    Player,
    win_status_for,
)

_ZOBRIST_CACHE: dict[tuple[int, int], _ZobristTable] = {}


class _ZobristTable:
    """Deterministic 64-bit Zobrist keys for a given (span, ncaps)."""

    def __init__(self, span: int, ncaps: int) -> None:
        rng = random.Random(0x4D45545241534F4E ^ (span << 16) ^ ncaps)
        self.turn_key: int = rng.getrandbits(64)
        self.brick_keys: dict[tuple[int, int, int], int] = {}
        self.cap_wall_keys: dict[tuple[int, int, int], int] = {}
        self.cap_free_pyramid_keys: dict[tuple[int, int], int] = {}
        for row in range(span):
            for col in range(span - row):
                self.cap_free_pyramid_keys[(row, col)] = rng.getrandbits(64)
                for owner in (0, 1):
                    self.brick_keys[(row, col, owner)] = rng.getrandbits(64)
                    self.cap_wall_keys[(owner, row, col)] = rng.getrandbits(64)

        self.cap_free_fringe_keys: dict[tuple[int, str, int], int] = {}
        for row in range(span):
            for side in ("left", "right"):
                for count in range(1, ncaps + 1):
                    self.cap_free_fringe_keys[(row, side, count)] = rng.getrandbits(64)

        self.cap_reserve_keys: dict[tuple[int, int], int] = {}
        for owner in (0, 1):
            for count in range(1, ncaps + 1):
                self.cap_reserve_keys[(owner, count)] = rng.getrandbits(64)


def _get_zobrist_table(span: int, ncaps: int) -> _ZobristTable:
    key = (span, ncaps)
    table = _ZOBRIST_CACHE.get(key)
    if table is None:
        table = _ZobristTable(span, ncaps)
        _ZOBRIST_CACHE[key] = table
    return table


class Game:
    """Stateless rules engine owning Metrason transitions, legality, and termination."""

    def __init__(self, config: GameConfig | None = None) -> None:
        self.config: GameConfig = config if config is not None else GameConfig()
        self.span: int = self.config.span
        self.ncaps: int = self.config.ncaps
        self._num_slots: int = 2 * self.span
        self._zobrist: _ZobristTable = _get_zobrist_table(self.span, self.ncaps)
        self._move_filters: tuple[MoveFilterFn, ...] = resolve_move_filters(
            self.config.move_filters
        )
        self._end_conditions: tuple[EndConditionFn, ...] = resolve_end_conditions(
            self.config.end_conditions
        )
        self._winner_rule: WinnerRuleFn = resolve_winner_rule(self.config.winner_rule)

    def new_state(self, seed: int | None = None) -> GameState:
        """Create a fresh starting GameState using the configured cap-spawn strategy."""
        rng = random.Random(seed)
        caps = spawn_caps(self.config, rng)
        return self.state_from_caps(caps, turn=Player.ORANGE)

    def state_from_caps(self, caps: list[Cap], turn: int = Player.ORANGE) -> GameState:
        """Build an initial empty-board GameState with an explicit list of caps."""
        n = self._num_slots
        bond = [0] * n
        for k in range(self.span):
            bond[2 * k] = 2 * k + 1
            bond[2 * k + 1] = 2 * k
        state = GameState(
            span=self.span,
            height=[0] * n,
            bond=bond,
            blocked=[0] * n,
            bricks={},
            row_counts=[[0, 0] for _ in range(self.span)],
            max_row=-1,
            caps=[c.copy() for c in caps],
            reserve=[
                sum(1 for c in caps if c.owner == 0 and c.location == CapLocation.IN_RESERVE),
                sum(1 for c in caps if c.owner == 1 and c.location == CapLocation.IN_RESERVE),
            ],
            turn=int(turn),
            ply=0,
            consecutive_retrievals=0,
            zobrist_hash=0,
            history_hashes={},
            status=GameStatus.ONGOING,
            end_reason=None,
        )
        # Re-apply blocking for any pre-placed ON_WALL caps.
        for cap in state.caps:
            if cap.location == CapLocation.ON_WALL:
                assert cap.row is not None and cap.col is not None
                start, end = self._block_range(cap.row + 2 * cap.col)
                for k in range(start, end):
                    state.blocked[k] += 1

        h = self.compute_hash(state)
        state.zobrist_hash = h
        state.history_hashes[h] = 1
        self.evaluate_terminal(state)
        return state

    def compute_hash(self, state: GameState) -> int:
        """Recompute the exact Zobrist hash of a GameState from scratch."""
        z = self._zobrist
        h = z.turn_key if state.turn == 1 else 0

        for (row, col), owner in state.bricks.items():
            h ^= z.brick_keys[(row, col, owner)]

        fringe_counts: dict[tuple[int, str], int] = {}
        for cap in state.caps:
            loc = cap.location
            if loc == CapLocation.ON_WALL:
                assert cap.row is not None and cap.col is not None
                h ^= z.cap_wall_keys[(cap.owner, cap.row, cap.col)]
            elif loc == CapLocation.FREE_IN_PYRAMID:
                assert cap.row is not None and cap.col is not None
                h ^= z.cap_free_pyramid_keys[(cap.row, cap.col)]
            elif loc == CapLocation.FREE_FRINGE:
                assert cap.row is not None and cap.side is not None
                fkey = (cap.row, cap.side)
                fringe_counts[fkey] = fringe_counts.get(fkey, 0) + 1

        for (row, side), count in fringe_counts.items():
            h ^= z.cap_free_fringe_keys[(row, side, count)]

        for owner in (0, 1):
            cnt = state.reserve[owner]
            if cnt > 0:
                h ^= z.cap_reserve_keys[(owner, cnt)]

        return h

    def _block_range(self, slot_j: int) -> tuple[int, int]:
        return max(0, slot_j - 1), min(self._num_slots, slot_j + 3)

    def _passes_filters(self, state: GameState, action: Action) -> bool:
        for hook in self._move_filters:
            if not hook(state, action, self):
                return False
        return True

    def _raw_brick_slot_legal(self, state: GameState, row: int, col: int) -> bool:
        if not (0 <= row < self.span and 0 <= col < self.span - row):
            return False
        j = row + 2 * col
        if j < 0 or j >= self._num_slots - 1:
            return False
        return (
            state.bond[j] == j + 1
            and state.height[j] == row
            and state.height[j + 1] == row
            and state.blocked[j] == 0
            and state.blocked[j + 1] == 0
        )

    def _find_free_in_pyramid_cap(self, state: GameState, row: int, col: int) -> Cap | None:
        best: Cap | None = None
        for cap in state.caps:
            if cap.location == CapLocation.FREE_IN_PYRAMID and cap.row == row and cap.col == col:
                if best is None or cap.cap_id < best.cap_id:
                    best = cap
        return best

    def _find_free_fringe_cap(self, state: GameState, row: int) -> Cap | None:
        best: Cap | None = None
        for cap in state.caps:
            if cap.location == CapLocation.FREE_FRINGE and cap.row == row:
                if best is None or cap.cap_id < best.cap_id:
                    best = cap
        return best

    def _find_reserve_cap(self, state: GameState, player: int) -> Cap | None:
        best: Cap | None = None
        for cap in state.caps:
            if cap.owner == player and cap.location == CapLocation.IN_RESERVE:
                if best is None or cap.cap_id < best.cap_id:
                    best = cap
        return best

    def _count_free_fringe(self, state: GameState, row: int, side: str) -> int:
        return sum(
            1
            for cap in state.caps
            if cap.location == CapLocation.FREE_FRINGE and cap.row == row and cap.side == side
        )

    def _free_brick_slots(self, state: GameState) -> list[tuple[int, int]]:
        """Return all geometrically legal, unblocked (row, col) brick slots."""
        slots: list[tuple[int, int]] = []
        bond = state.bond
        height = state.height
        blocked = state.blocked
        span = self.span
        for j in range(self._num_slots - 1):
            if bond[j] == j + 1 and height[j] == height[j + 1]:
                if blocked[j] == 0 and blocked[j + 1] == 0:
                    row = height[j]
                    if 0 <= row < span:
                        col = (j - row) // 2
                        slots.append((row, col))
        return slots

    def _brick_actions(self, state: GameState) -> list[Action]:
        """Return all legal brick-placement actions (plain and with reserve cap)."""
        actions: list[Action] = []
        has_reserve = state.reserve[state.turn] > 0
        for row, col in self._free_brick_slots(state):
            place_act = Action.place_brick(row, col)
            if self._passes_filters(state, place_act):
                actions.append(place_act)

            if has_reserve:
                # Forbidden if placing a brick here would capture any free cap (§5.3 / at most 1).
                if (
                    self._find_free_in_pyramid_cap(state, row, col) is None
                    and self._find_free_fringe_cap(state, row) is None
                ):
                    with_cap_act = Action.place_brick_with_cap(row, col)
                    if self._passes_filters(state, with_cap_act):
                        actions.append(with_cap_act)
        return actions

    def _retrieve_actions(self, state: GameState) -> list[Action]:
        """Return all legal cap-retrieval actions for the active player."""
        actions: list[Action] = []
        turn = state.turn
        for cap in sorted(state.caps, key=lambda c: c.cap_id):
            if cap.owner == turn and cap.location == CapLocation.ON_WALL:
                act = Action.retrieve_cap(cap.cap_id)
                if self._passes_filters(state, act):
                    actions.append(act)
        return actions

    def has_legal_brick_move(self, state: GameState) -> bool:
        """Return True iff the active player has at least one legal brick placement."""
        has_reserve = state.reserve[state.turn] > 0
        for row, col in self._free_brick_slots(state):
            if self._passes_filters(state, Action.place_brick(row, col)):
                return True
            if has_reserve:
                if (
                    self._find_free_in_pyramid_cap(state, row, col) is None
                    and self._find_free_fringe_cap(state, row) is None
                    and self._passes_filters(state, Action.place_brick_with_cap(row, col))
                ):
                    return True
        return False

    def legal_actions(self, state: GameState) -> list[Action]:
        """Return all legal actions for the active player ([] if game is terminal)."""
        if state.status != GameStatus.ONGOING:
            return []
        actions = self._brick_actions(state)
        actions.extend(self._retrieve_actions(state))
        return actions

    def row_leader(self, state: GameState) -> int | str | None:
        """Compute the current winner-rule leader (0, 1, 'tie', or None)."""
        return self._winner_rule(state, self)

    def evaluate_terminal(self, state: GameState) -> GameStatus:
        """Update and return state.status and state.end_reason per PDF §8–§9."""
        # 1. Custom end-condition hooks.
        for hook in self._end_conditions:
            result = hook(state, self)
            if result is not None:
                state.status, state.end_reason = result
                return state.status

        # 2. Cap victory (all ncaps owned by one player).
        if self.ncaps > 0:
            for player in (Player.ORANGE, Player.ROSE):
                if state.caps_owned(player) == self.ncaps:
                    state.status = win_status_for(player)
                    state.end_reason = "all_caps"
                    return state.status

        # 3. Optional loop / repetition draw guards.
        if (
            self.config.max_consecutive_retrievals is not None
            and state.consecutive_retrievals >= self.config.max_consecutive_retrievals
        ):
            state.status = GameStatus.DRAW
            state.end_reason = "repetition"
            return state.status

        if (
            self.config.allow_repetition_draw
            and state.history_hashes.get(state.zobrist_hash, 0) >= 3
        ):
            state.status = GameStatus.DRAW
            state.end_reason = "repetition"
            return state.status

        # 4. Stalemate / no legal brick placement for active player (PDF §8–§9).
        if not self.has_legal_brick_move(state):
            leader = self.row_leader(state)
            if leader == state.turn:
                state.status = win_status_for(state.turn)
                state.end_reason = "stalemate_win"
                return state.status

            if self._retrieve_actions(state):
                state.status = GameStatus.ONGOING
                state.end_reason = None
                return state.status

            if leader == Player.ORANGE or leader == Player.ROSE:
                state.status = win_status_for(leader)
                state.end_reason = "stalemate_win"
            else:
                state.status = GameStatus.DRAW
                state.end_reason = "stalemate_draw"
            return state.status

        state.status = GameStatus.ONGOING
        state.end_reason = None
        return state.status

    def apply_move(self, state: GameState, action: Action) -> UndoToken:
        """Apply action in place to state and return an UndoToken to reverse it."""
        if state.status != GameStatus.ONGOING:
            raise ValueError(f"Cannot apply move to terminal state ({state.status.name})")

        if not self._passes_filters(state, action):
            raise ValueError(f"Action rejected by move filter: {action}")

        z = self._zobrist
        turn = state.turn
        token = UndoToken(
            action=action,
            prev_turn=turn,
            prev_ply=state.ply,
            prev_status=state.status,
            prev_end_reason=state.end_reason,
            prev_max_row=state.max_row,
            prev_consecutive_retrievals=state.consecutive_retrievals,
            prev_zobrist_hash=state.zobrist_hash,
            hash_incremented=None,
        )

        h = state.zobrist_hash
        atype = action.action_type

        if atype == ActionType.PLACE_BRICK or atype == ActionType.PLACE_BRICK_WITH_CAP:
            if action.row is None or action.col is None:
                raise ValueError(f"Brick action requires row and col: {action}")
            row, col = action.row, action.col
            if not self._raw_brick_slot_legal(state, row, col):
                raise ValueError(f"Illegal brick slot ({row}, {col})")

            reserve_cap: Cap | None = None
            if atype == ActionType.PLACE_BRICK_WITH_CAP:
                if (
                    self._find_free_in_pyramid_cap(state, row, col) is not None
                    or self._find_free_fringe_cap(state, row) is not None
                ):
                    raise ValueError(
                        f"Cannot place brick with reserve cap on free-cap slot/row ({row}, {col})"
                    )
                reserve_cap = self._find_reserve_cap(state, turn)
                if reserve_cap is None:
                    raise ValueError(f"Player {turn} has no cap in reserve")

            j = row + 2 * col
            token.brick_placed = True
            token.slot_j = j
            token.brick_row = row
            token.brick_col = col
            token.brick_owner = turn
            token.prev_bond_j = state.bond[j]
            token.prev_bond_j1 = state.bond[j + 1]

            state.height[j] += 1
            state.height[j + 1] += 1
            state.bond[j] = j - 1
            state.bond[j + 1] = j + 2
            state.bricks[(row, col)] = turn
            state.row_counts[row][turn] += 1
            if row > state.max_row:
                state.max_row = row
            h ^= z.brick_keys[(row, col, turn)]

            if atype == ActionType.PLACE_BRICK:
                # PDF §5.3: in-pyramid free cap strictly beats fringe cap on same row.
                captured = self._find_free_in_pyramid_cap(state, row, col)
                if captured is None:
                    captured = self._find_free_fringe_cap(state, row)

                if captured is not None:
                    token.cap_changed = True
                    token.cap_id = captured.cap_id
                    token.prev_cap_owner = captured.owner
                    token.prev_cap_location = captured.location
                    token.prev_cap_row = captured.row
                    token.prev_cap_col = captured.col
                    token.prev_cap_side = captured.side

                    if captured.location == CapLocation.FREE_IN_PYRAMID:
                        assert captured.row is not None and captured.col is not None
                        h ^= z.cap_free_pyramid_keys[(captured.row, captured.col)]
                    else:
                        assert captured.row is not None and captured.side is not None
                        old_cnt = self._count_free_fringe(state, captured.row, captured.side)
                        h ^= z.cap_free_fringe_keys[(captured.row, captured.side, old_cnt)]
                        if old_cnt > 1:
                            h ^= z.cap_free_fringe_keys[(captured.row, captured.side, old_cnt - 1)]

                    captured.owner = turn
                    captured.location = CapLocation.ON_WALL
                    captured.row = row
                    captured.col = col
                    captured.side = None
                    h ^= z.cap_wall_keys[(turn, row, col)]

                    start, end = self._block_range(j)
                    token.blocked_start = start
                    token.blocked_end = end
                    token.blocked_delta = 1
                    for k in range(start, end):
                        state.blocked[k] += 1
            else:
                assert reserve_cap is not None
                token.cap_changed = True
                token.cap_id = reserve_cap.cap_id
                token.prev_cap_owner = reserve_cap.owner
                token.prev_cap_location = reserve_cap.location
                token.prev_cap_row = reserve_cap.row
                token.prev_cap_col = reserve_cap.col
                token.prev_cap_side = reserve_cap.side
                token.reserve_player = turn
                token.reserve_delta = -1

                old_res = state.reserve[turn]
                h ^= z.cap_reserve_keys[(turn, old_res)]
                state.reserve[turn] = old_res - 1
                if old_res - 1 > 0:
                    h ^= z.cap_reserve_keys[(turn, old_res - 1)]

                reserve_cap.location = CapLocation.ON_WALL
                reserve_cap.row = row
                reserve_cap.col = col
                reserve_cap.side = None
                h ^= z.cap_wall_keys[(turn, row, col)]

                start, end = self._block_range(j)
                token.blocked_start = start
                token.blocked_end = end
                token.blocked_delta = 1
                for k in range(start, end):
                    state.blocked[k] += 1

            state.consecutive_retrievals = 0

        elif atype == ActionType.RETRIEVE_CAP:
            if action.cap_id is None:
                raise ValueError(f"RETRIEVE_CAP requires cap_id: {action}")
            cap = next((c for c in state.caps if c.cap_id == action.cap_id), None)
            if cap is None or cap.owner != turn or cap.location != CapLocation.ON_WALL:
                raise ValueError(f"Illegal cap retrieval for player {turn}: cap_id={action.cap_id}")
            assert cap.row is not None and cap.col is not None

            token.cap_changed = True
            token.cap_id = cap.cap_id
            token.prev_cap_owner = cap.owner
            token.prev_cap_location = cap.location
            token.prev_cap_row = cap.row
            token.prev_cap_col = cap.col
            token.prev_cap_side = cap.side
            token.reserve_player = turn
            token.reserve_delta = 1

            h ^= z.cap_wall_keys[(turn, cap.row, cap.col)]
            j = cap.row + 2 * cap.col
            start, end = self._block_range(j)
            token.blocked_start = start
            token.blocked_end = end
            token.blocked_delta = -1
            for k in range(start, end):
                state.blocked[k] -= 1

            old_res = state.reserve[turn]
            if old_res > 0:
                h ^= z.cap_reserve_keys[(turn, old_res)]
            state.reserve[turn] = old_res + 1
            h ^= z.cap_reserve_keys[(turn, old_res + 1)]

            cap.location = CapLocation.IN_RESERVE
            cap.row = None
            cap.col = None
            cap.side = None

            state.consecutive_retrievals += 1
        else:
            raise ValueError(f"Unknown action type: {atype}")

        # Flip turn and finalize Zobrist hash + repetition history.
        state.turn = 1 - turn
        state.ply += 1
        h ^= z.turn_key
        state.zobrist_hash = h
        state.history_hashes[h] = state.history_hashes.get(h, 0) + 1
        token.hash_incremented = h

        self.evaluate_terminal(state)
        return token

    def undo_move(self, state: GameState, token: UndoToken) -> None:
        """Restore state to the exact snapshot before apply_move produced token."""
        if token.hash_incremented is not None:
            cnt = state.history_hashes[token.hash_incremented]
            if cnt <= 1:
                del state.history_hashes[token.hash_incremented]
            else:
                state.history_hashes[token.hash_incremented] = cnt - 1

        if token.cap_changed:
            cap = next(c for c in state.caps if c.cap_id == token.cap_id)
            assert token.prev_cap_location is not None
            cap.owner = token.prev_cap_owner
            cap.location = token.prev_cap_location
            cap.row = token.prev_cap_row
            cap.col = token.prev_cap_col
            cap.side = token.prev_cap_side

            if token.blocked_delta != 0:
                delta = -token.blocked_delta
                for k in range(token.blocked_start, token.blocked_end):
                    state.blocked[k] += delta

            if token.reserve_delta != 0:
                state.reserve[token.reserve_player] -= token.reserve_delta

        if token.brick_placed:
            j = token.slot_j
            state.height[j] -= 1
            state.height[j + 1] -= 1
            state.bond[j] = token.prev_bond_j
            state.bond[j + 1] = token.prev_bond_j1
            del state.bricks[(token.brick_row, token.brick_col)]
            state.row_counts[token.brick_row][token.brick_owner] -= 1

        state.turn = token.prev_turn
        state.ply = token.prev_ply
        state.status = token.prev_status
        state.end_reason = token.prev_end_reason
        state.max_row = token.prev_max_row
        state.consecutive_retrievals = token.prev_consecutive_retrievals
        state.zobrist_hash = token.prev_zobrist_hash
