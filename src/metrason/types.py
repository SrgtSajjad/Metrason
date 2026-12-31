"""Core data types and configuration for Metrason."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, IntEnum

FixedCapSpec = tuple[int, int] | tuple[int, str]


class Player(IntEnum):
    """The two players of Metrason."""

    ORANGE = 0
    ROSE = 1


def opponent(player: int) -> int:
    """Return the opposing player index (0 <-> 1)."""
    return 1 - player


class GameStatus(IntEnum):
    """Outcome status of a Metrason game state."""

    ONGOING = 0
    WIN_ORANGE = 1
    WIN_ROSE = 2
    DRAW = 3


def win_status_for(player: int) -> GameStatus:
    """Return the winning GameStatus corresponding to player index."""
    return GameStatus.WIN_ORANGE if player == Player.ORANGE else GameStatus.WIN_ROSE


class ActionType(str, Enum):
    """Legal move categories in Metrason."""

    PLACE_BRICK = "PLACE_BRICK"
    RETRIEVE_CAP = "RETRIEVE_CAP"
    PLACE_BRICK_WITH_CAP = "PLACE_BRICK_WITH_CAP"


class CapLocation(str, Enum):
    """Possible locations of a cap."""

    FREE_IN_PYRAMID = "FREE_IN_PYRAMID"
    FREE_FRINGE = "FREE_FRINGE"
    ON_WALL = "ON_WALL"
    IN_RESERVE = "IN_RESERVE"


@dataclass
class Cap:
    """Represents one cap on the board, fringe, wall, or in a player's reserve."""

    cap_id: int
    owner: int  # -1 = free, 0 = ORANGE, 1 = ROSE
    location: CapLocation
    row: int | None = None
    col: int | None = None
    side: str | None = None  # "left" or "right" when FREE_FRINGE

    def copy(self) -> Cap:
        return Cap(
            cap_id=self.cap_id,
            owner=self.owner,
            location=self.location,
            row=self.row,
            col=self.col,
            side=self.side,
        )


@dataclass(frozen=True)
class Action:
    """Immutable player action."""

    action_type: ActionType
    row: int | None = None
    col: int | None = None
    cap_id: int | None = None

    @classmethod
    def place_brick(cls, row: int, col: int) -> Action:
        return cls(ActionType.PLACE_BRICK, row=row, col=col)

    @classmethod
    def retrieve_cap(cls, cap_id: int) -> Action:
        return cls(ActionType.RETRIEVE_CAP, cap_id=cap_id)

    @classmethod
    def place_brick_with_cap(cls, row: int, col: int) -> Action:
        return cls(ActionType.PLACE_BRICK_WITH_CAP, row=row, col=col)


@dataclass(frozen=True)
class GameConfig:
    """Configuration and pluggable rule hooks for a Metrason game."""

    span: int = 15
    ncaps: int = 3
    cap_spawn: str = "classic_random"  # "classic_random" | "symmetric_mirror" | "fixed"
    fixed_caps: tuple[FixedCapSpec, ...] = ()
    max_consecutive_retrievals: int | None = 20
    allow_repetition_draw: bool = True
    move_filters: tuple[str, ...] = ("no_cap_on_ground",)
    end_conditions: tuple[str, ...] = ()
    winner_rule: str = "caps_tiebreak"

    def __post_init__(self) -> None:
        if self.span < 1:
            raise ValueError(f"span must be >= 1, got {self.span}")
        if self.ncaps < 0:
            raise ValueError(f"ncaps must be >= 0, got {self.ncaps}")
        if self.max_consecutive_retrievals is not None and self.max_consecutive_retrievals < 1:
            raise ValueError(
                "max_consecutive_retrievals must be >= 1 or None, "
                f"got {self.max_consecutive_retrievals}"
            )
