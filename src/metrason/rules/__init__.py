"""Pluggable rule hooks: cap spawning, end conditions, winner rules, and move filters."""

from metrason.rules.end_conds import (
    END_CONDITIONS,
    register_end_condition,
    resolve_end_conditions,
)
from metrason.rules.filters import (
    MOVE_FILTERS,
    register_move_filter,
    resolve_move_filters,
)
from metrason.rules.spawning import (
    SPAWN_STRATEGIES,
    register_spawn_strategy,
    spawn_caps,
)
from metrason.rules.winners import (
    WINNER_RULES,
    register_winner_rule,
    resolve_winner_rule,
)

__all__ = [
    "END_CONDITIONS",
    "MOVE_FILTERS",
    "SPAWN_STRATEGIES",
    "WINNER_RULES",
    "register_end_condition",
    "register_move_filter",
    "register_spawn_strategy",
    "register_winner_rule",
    "resolve_end_conditions",
    "resolve_move_filters",
    "resolve_winner_rule",
    "spawn_caps",
]
