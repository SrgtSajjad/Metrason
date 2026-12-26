"""Base Agent protocol and SearchStats dataclass (strictly decoupled from Env)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from metrason.game import Game
from metrason.state import GameState
from metrason.types import Action


@dataclass
class SearchStats:
    """Telemetry returned alongside an agent's chosen action."""

    nodes: int = 0
    depth: int = 0
    elapsed_ms: float = 0.0
    score: float = 0.0
    tt_hits: int = 0
    cutoffs: int = 0
    extra: dict[str, object] = field(default_factory=dict)


class Agent(ABC):
    """Abstract base class for Metrason game-playing agents."""

    name: str = "Agent"

    @abstractmethod
    def select_action(self, game: Game, state: GameState) -> tuple[Action, SearchStats]:
        """Choose a legal action for state.turn and return (action, stats)."""

    def __call__(self, game: Game, state: GameState) -> Action:
        """Allow direct use as a policy callable in Env.play_match."""
        action, _stats = self.select_action(game, state)
        return action
