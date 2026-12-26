"""Pluggable legal-move filter hooks."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from metrason.types import Action, ActionType

if TYPE_CHECKING:
    from metrason.game import Game
    from metrason.state import GameState

MoveFilterFn = Callable[["GameState", Action, "Game"], bool]


def _no_cap_on_ground(state: GameState, action: Action, game: Game) -> bool:
    """Variant rule: forbid placing a reserve cap together with a row-0 brick.

    Note: rules/spawning.py also skips row 0 when spawning caps for this filter.
    """
    del state, game
    if action.action_type == ActionType.PLACE_BRICK_WITH_CAP and action.row == 0:
        return False
    return True


MOVE_FILTERS: dict[str, MoveFilterFn] = {
    "no_cap_on_ground": _no_cap_on_ground,
}


def register_move_filter(name: str, fn: MoveFilterFn) -> None:
    """Register a custom legal-move filter hook.

    The hook returns True if the candidate action is allowed, False to filter it out.
    """
    MOVE_FILTERS[name] = fn


def resolve_move_filters(names: tuple[str, ...]) -> tuple[MoveFilterFn, ...]:
    """Resolve configured move-filter names into callables."""
    hooks: list[MoveFilterFn] = []
    for name in names:
        if name not in MOVE_FILTERS:
            raise ValueError(f"Unknown move filter {name!r}; available: {sorted(MOVE_FILTERS)}")
        hooks.append(MOVE_FILTERS[name])
    return tuple(hooks)
