"""1-ply greedy agent using any Evaluator."""

from __future__ import annotations

import random
import time

from metrason.agents.base import Agent, SearchStats
from metrason.evals.base import Evaluator
from metrason.game import Game
from metrason.state import GameState
from metrason.types import Action


class GreedyAgent(Agent):
    """Picks the 1-ply action maximizing evaluator.evaluate(game, next_state, me)."""

    def __init__(
        self,
        evaluator: Evaluator,
        seed: int | None = None,
        name: str = "Greedy",
    ) -> None:
        self.evaluator = evaluator
        self.name = name
        self._rng = random.Random(seed) if seed is not None else None

    def select_action(self, game: Game, state: GameState) -> tuple[Action, SearchStats]:
        t0 = time.perf_counter()
        actions = game.legal_actions(state)
        if not actions:
            raise ValueError("Cannot select an action from a terminal state")

        me = state.turn
        best_score = float("-inf")
        best_actions: list[Action] = []

        for action in actions:
            tok = game.apply_move(state, action)
            score = self.evaluator.evaluate(game, state, me)
            game.undo_move(state, tok)

            if score > best_score:
                best_score = score
                best_actions = [action]
            elif score == best_score:
                best_actions.append(action)

        chosen = (
            self._rng.choice(best_actions)
            if self._rng is not None and len(best_actions) > 1
            else best_actions[0]
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return chosen, SearchStats(
            nodes=len(actions),
            depth=1,
            elapsed_ms=elapsed_ms,
            score=best_score,
        )
