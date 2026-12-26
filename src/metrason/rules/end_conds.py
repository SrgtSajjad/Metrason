"""Pluggable custom end-condition hooks."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from metrason.types import GameStatus

if TYPE_CHECKING:
    from metrason.game import Game
    from metrason.state import GameState

EndConditionFn = Callable[["GameState", "Game"], tuple[GameStatus, str] | None]

END_CONDITIONS: dict[str, EndConditionFn] = {}


def register_end_condition(name: str, fn: EndConditionFn) -> None:
    """Register a custom end-condition hook.

    The hook returns (GameStatus, end_reason) when the game should terminate,
    or None to continue evaluating subsequent rules.
    """
    END_CONDITIONS[name] = fn


def resolve_end_conditions(names: tuple[str, ...]) -> tuple[EndConditionFn, ...]:
    """Resolve configured end-condition names into callables."""
    hooks: list[EndConditionFn] = []
    for name in names:
        if name not in END_CONDITIONS:
            raise ValueError(
                f"Unknown end condition {name!r}; available: {sorted(END_CONDITIONS)}"
            )
        hooks.append(END_CONDITIONS[name])
    return tuple(hooks)
