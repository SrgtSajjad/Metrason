"""Evaluator protocol and shared scoring constants (pure Python stdlib)."""

from __future__ import annotations

from typing import Protocol

from metrason.game import Game
from metrason.state import GameState
from metrason.types import GameStatus, Player

WIN_SCORE: float = 1000.0


def terminal_score(state: GameState, perspective: int) -> float | None:
    """Return exact terminal score from perspective, or None if state is ONGOING."""
    if state.status == GameStatus.ONGOING:
        return None
    if state.status == GameStatus.DRAW:
        return 0.0
    winner = Player.ORANGE if state.status == GameStatus.WIN_ORANGE else Player.ROSE
    score = WIN_SCORE - state.ply
    return score if winner == perspective else -score


class Evaluator(Protocol):
    """Protocol implemented by heuristic and ML state evaluators."""

    def evaluate(self, game: Game, state: GameState, perspective: int) -> float:
        """Score state from the viewpoint of perspective (0=ORANGE, 1=ROSE)."""
        ...
