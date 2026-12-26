"""Metrason game engine, AI agents, and evaluation utilities (pure Python stdlib)."""

from metrason.env import Env, MatchRecord, StepResult
from metrason.game import Game
from metrason.state import GameState, UndoToken
from metrason.types import Action, ActionType, Cap, CapLocation, GameConfig, GameStatus, Player

__version__ = "0.1.0"

__all__ = [
    "Action",
    "ActionType",
    "Cap",
    "CapLocation",
    "Env",
    "Game",
    "GameConfig",
    "GameState",
    "GameStatus",
    "MatchRecord",
    "Player",
    "StepResult",
    "UndoToken",
    "__version__",
]
