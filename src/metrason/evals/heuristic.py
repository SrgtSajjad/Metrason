"""Hand-crafted baseline linear evaluator using the shared 12-feature vector."""

from __future__ import annotations

from collections.abc import Sequence

from metrason.evals.base import terminal_score
from metrason.evals.features import extract_features
from metrason.game import Game
from metrason.state import GameState

# Order matches evals.features.FEATURE_NAMES.
DEFAULT_WEIGHTS: tuple[float, ...] = (
    18.0,  # cap_owned_diff
    2.5,   # cap_on_wall_diff
    4.5,   # cap_reserve_diff
    6.0,   # top_row_diff
    10.0,  # top_row_is_pure_mine
    2.5,   # second_row_diff
    8.0,   # weighted_height_diff
    9.0,   # next_row_cap_threat
    7.5,   # fringe_cap_reach
    1.5,   # mobility_diff
    1.5,   # blocking_pressure
    4.0,   # highest_brick_diff
)


class HeuristicEval:
    """Linear hand-tuned evaluator serving as the baseline for search and ML comparison."""

    def __init__(self, weights: Sequence[float] = DEFAULT_WEIGHTS, bias: float = 0.0) -> None:
        if len(weights) != len(DEFAULT_WEIGHTS):
            raise ValueError(
                f"Expected {len(DEFAULT_WEIGHTS)} weights, got {len(weights)}"
            )
        self.weights: tuple[float, ...] = tuple(float(w) for w in weights)
        self.bias: float = float(bias)

    def evaluate(self, game: Game, state: GameState, perspective: int) -> float:
        term = terminal_score(state, perspective)
        if term is not None:
            return term
        feats = extract_features(game, state, perspective)
        return self.bias + sum(w * f for w, f in zip(self.weights, feats, strict=True))
