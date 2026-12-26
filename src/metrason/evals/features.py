"""Shared 12-feature extractor for heuristic and ML evaluators (pure Python stdlib).

All features are strictly anti-symmetric: f(state, 0) == -f(state, 1).
"""

from __future__ import annotations

from metrason.game import Game
from metrason.state import GameState
from metrason.types import CapLocation

FEATURE_NAMES: tuple[str, ...] = (
    "cap_owned_diff",
    "cap_on_wall_diff",
    "cap_reserve_diff",
    "top_row_diff",
    "top_row_is_pure_mine",
    "second_row_diff",
    "weighted_height_diff",
    "next_row_cap_threat",
    "fringe_cap_reach",
    "mobility_diff",
    "blocking_pressure",
    "highest_brick_diff",
)


def extract_features(game: Game, state: GameState, perspective: int) -> list[float]:
    """Extract the 12 anti-symmetric positional features from perspective's viewpoint."""
    me = perspective
    opp = 1 - perspective
    span = state.span
    ncaps = game.ncaps
    inv_ncaps = 1.0 / ncaps if ncaps > 0 else 0.0

    # Cap ownership, wall, reserve, and blocking pressure.
    owned_me = 0
    owned_opp = 0
    wall_me = 0
    wall_opp = 0
    block_me = 0
    block_opp = 0
    free_pyramid: set[tuple[int, int]] = set()
    free_fringe_rows: list[int] = []
    num_slots = 2 * span

    for cap in state.caps:
        loc = cap.location
        if loc == CapLocation.FREE_IN_PYRAMID:
            assert cap.row is not None and cap.col is not None
            free_pyramid.add((cap.row, cap.col))
        elif loc == CapLocation.FREE_FRINGE:
            assert cap.row is not None
            free_fringe_rows.append(cap.row)
        elif cap.owner == me:
            owned_me += 1
            if loc == CapLocation.ON_WALL:
                wall_me += 1
                assert cap.row is not None and cap.col is not None
                j = cap.row + 2 * cap.col
                block_me += min(num_slots, j + 3) - max(0, j - 1)
        elif cap.owner == opp:
            owned_opp += 1
            if loc == CapLocation.ON_WALL:
                wall_opp += 1
                assert cap.row is not None and cap.col is not None
                j = cap.row + 2 * cap.col
                block_opp += min(num_slots, j + 3) - max(0, j - 1)

    cap_owned_diff = (owned_me - owned_opp) * inv_ncaps
    cap_on_wall_diff = (wall_me - wall_opp) * inv_ncaps
    cap_reserve_diff = (state.reserve[me] - state.reserve[opp]) * inv_ncaps
    blocking_pressure = (block_me - block_opp) / float(num_slots)

    # Row-level brick control and highest brick per player.
    max_row = state.max_row
    row_counts = state.row_counts
    if max_row >= 0:
        top_me, top_opp = row_counts[max_row][me], row_counts[max_row][opp]
        top_width = float(span - max_row)
        top_row_diff = (top_me - top_opp) / top_width
        if top_me > 0 and top_opp == 0:
            top_row_is_pure_mine = 1.0
        elif top_opp > 0 and top_me == 0:
            top_row_is_pure_mine = -1.0
        else:
            top_row_is_pure_mine = 0.0
    else:
        top_row_diff = 0.0
        top_row_is_pure_mine = 0.0

    if max_row >= 1:
        r2 = max_row - 1
        second_width = float(span - r2)
        second_row_diff = (row_counts[r2][me] - row_counts[r2][opp]) / second_width
    else:
        second_row_diff = 0.0

    weighted_sum = 0.0
    max_brick_me = -1
    max_brick_opp = -1
    for r in range(max_row + 1):
        rc = row_counts[r]
        c_me = rc[me]
        c_opp = rc[opp]
        if c_me or c_opp:
            weighted_sum += (r + 1) * (c_me - c_opp)
            if c_me > 0:
                max_brick_me = r
            if c_opp > 0:
                max_brick_opp = r

    weighted_denom = float(span * (span + 1)) * 0.5
    weighted_height_diff = weighted_sum / weighted_denom
    highest_brick_diff = (max_brick_me - max_brick_opp) / float(span)

    # Legal-slot scan for reachable caps and tempo mobility (anti-symmetric by turn).
    legal_slots = game._free_brick_slots(state)
    turn_sign = 1.0 if state.turn == me else -1.0

    reachable_pyramid = 0
    legal_rows: set[int] = set()
    for slot in legal_slots:
        legal_rows.add(slot[0])
        if slot in free_pyramid:
            reachable_pyramid += 1

    reachable_fringe = sum(1 for r in free_fringe_rows if r in legal_rows)
    next_row_cap_threat = turn_sign * reachable_pyramid * inv_ncaps
    fringe_cap_reach = turn_sign * reachable_fringe * inv_ncaps
    mobility_diff = turn_sign * min(1.0, len(legal_slots) / float(span))

    return [
        cap_owned_diff,
        cap_on_wall_diff,
        cap_reserve_diff,
        top_row_diff,
        top_row_is_pure_mine,
        second_row_diff,
        weighted_height_diff,
        next_row_cap_threat,
        fringe_cap_reach,
        mobility_diff,
        blocking_pressure,
        highest_brick_diff,
    ]
