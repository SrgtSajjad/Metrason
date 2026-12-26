"""Mutable game state, copy helper, and undo token for Metrason."""

from __future__ import annotations

from dataclasses import dataclass

from metrason.types import Action, Cap, CapLocation, GameStatus


@dataclass
class GameState:
    """Complete state of a Metrason match using 0-indexed half-brick slots."""

    span: int
    height: list[int]
    bond: list[int]
    blocked: list[int]
    bricks: dict[tuple[int, int], int]
    row_counts: list[list[int]]
    max_row: int
    caps: list[Cap]
    reserve: list[int]
    turn: int
    ply: int
    consecutive_retrievals: int
    zobrist_hash: int
    history_hashes: dict[int, int]
    status: GameStatus = GameStatus.ONGOING
    end_reason: str | None = None

    def copy(self) -> GameState:
        """Return an independent deep copy without copy.deepcopy overhead."""
        return GameState(
            span=self.span,
            height=self.height.copy(),
            bond=self.bond.copy(),
            blocked=self.blocked.copy(),
            bricks=self.bricks.copy(),
            row_counts=[[rc[0], rc[1]] for rc in self.row_counts],
            max_row=self.max_row,
            caps=[c.copy() for c in self.caps],
            reserve=self.reserve.copy(),
            turn=self.turn,
            ply=self.ply,
            consecutive_retrievals=self.consecutive_retrievals,
            zobrist_hash=self.zobrist_hash,
            history_hashes=self.history_hashes.copy(),
            status=self.status,
            end_reason=self.end_reason,
        )

    def caps_owned(self, player: int) -> int:
        """Count total caps owned by player (on wall plus in reserve)."""
        return sum(1 for c in self.caps if c.owner == player)


@dataclass
class UndoToken:
    """Minimal reversible snapshot produced by Game.apply_move."""

    action: Action
    prev_turn: int
    prev_ply: int
    prev_status: GameStatus
    prev_end_reason: str | None
    prev_max_row: int
    prev_consecutive_retrievals: int
    prev_zobrist_hash: int
    hash_incremented: int | None
    # Brick placement undo fields (when a brick was placed)
    brick_placed: bool = False
    slot_j: int = -1
    brick_row: int = -1
    brick_col: int = -1
    brick_owner: int = -1
    prev_bond_j: int = -1
    prev_bond_j1: int = -1
    # Cap mutation undo fields (when any cap changed state)
    cap_changed: bool = False
    cap_id: int = -1
    prev_cap_owner: int = -1
    prev_cap_location: CapLocation | None = None
    prev_cap_row: int | None = None
    prev_cap_col: int | None = None
    prev_cap_side: str | None = None
    blocked_start: int = 0
    blocked_end: int = 0
    blocked_delta: int = 0
    reserve_player: int = -1
    reserve_delta: int = 0
