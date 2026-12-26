"""Pluggable winner-determination rules for stalemate/end-of-game states."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from metrason.game import Game
    from metrason.state import GameState

# Return 0 (ORANGE), 1 (ROSE), "tie", or None (empty board).
LeaderResult = int | str | None
WinnerRuleFn = Callable[["GameState", "Game"], LeaderResult]


def _standard_winner(state: GameState, game: Game) -> LeaderResult:
    """PDF §8–§9: exclusive brick owner on the highest occupied row wins."""
    del game
    if state.max_row < 0:
        return None
    orange, rose = state.row_counts[state.max_row]
    if orange > 0 and rose == 0:
        return 0
    if rose > 0 and orange == 0:
        return 1
    if orange > 0 and rose > 0:
        return "tie"
    return None


def _caps_tiebreak_winner(state: GameState, game: Game) -> LeaderResult:
    """Variant example: standard highest-row leader, tie-broken by total caps owned."""
    leader = _standard_winner(state, game)
    if leader != "tie":
        return leader
    c0 = state.caps_owned(0)
    c1 = state.caps_owned(1)
    if c0 > c1:
        return 0
    if c1 > c0:
        return 1
    return "tie"


WINNER_RULES: dict[str, WinnerRuleFn] = {
    "standard": _standard_winner,
    "caps_tiebreak": _caps_tiebreak_winner,
}


def register_winner_rule(name: str, fn: WinnerRuleFn) -> None:
    """Register a custom winner-rule hook."""
    WINNER_RULES[name] = fn


def resolve_winner_rule(name: str) -> WinnerRuleFn:
    """Resolve a configured winner-rule name into a callable."""
    if name not in WINNER_RULES:
        raise ValueError(f"Unknown winner_rule {name!r}; available: {sorted(WINNER_RULES)}")
    return WINNER_RULES[name]
