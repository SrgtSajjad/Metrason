"""Uniform random legal-move baseline agent."""

from __future__ import annotations

import random
import time

from metrason.agents.base import Agent, SearchStats
from metrason.game import Game
from metrason.state import GameState
from metrason.types import Action


class RandomAgent(Agent):
    """Selects uniformly at random among legal actions."""

    def __init__(self, seed: int | None = None, name: str = "Random") -> None:
        self.name = name
        self._rng = random.Random(seed)

    def select_action(self, game: Game, state: GameState) -> tuple[Action, SearchStats]:
        t0 = time.perf_counter()
        actions = game.legal_actions(state)
        if not actions:
            raise ValueError("Cannot select an action from a terminal state")
        chosen = self._rng.choice(actions)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return chosen, SearchStats(nodes=len(actions), depth=0, elapsed_ms=elapsed_ms)
