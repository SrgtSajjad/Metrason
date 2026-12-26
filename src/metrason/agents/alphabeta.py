"""Negamax Alpha-Beta agent with iterative deepening, Zobrist TT, and move ordering."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass

from metrason.agents.base import Agent, SearchStats
from metrason.evals.base import WIN_SCORE, Evaluator, terminal_score
from metrason.game import Game
from metrason.state import GameState
from metrason.types import Action, ActionType, CapLocation, GameStatus

_TT_EXACT = 0
_TT_LOWER = 1
_TT_UPPER = 2
_MATE_THRESHOLD = WIN_SCORE - 500.0


class _SearchTimeout(Exception):
    """Internal control-flow signal raised when time_limit_ms expires."""


@dataclass(slots=True)
class _TTEntry:
    depth: int
    flag: int
    score: float
    best_move: Action | None


def _to_tt_score(score: float, ply: int) -> float:
    if score > _MATE_THRESHOLD:
        return score + ply
    if score < -_MATE_THRESHOLD:
        return score - ply
    return score


def _from_tt_score(score: float, ply: int) -> float:
    if score > _MATE_THRESHOLD:
        return score - ply
    if score < -_MATE_THRESHOLD:
        return score + ply
    return score


class AlphaBetaAgent(Agent):
    """Negamax Alpha-Beta search agent with iterative deepening, TT, and ordering."""

    def __init__(
        self,
        evaluator: Evaluator,
        max_depth: int = 3,
        time_limit_ms: float | None = None,
        *,
        use_tt: bool = True,
        use_ordering: bool = True,
        use_alpha_beta: bool = True,
        max_tt_size: int = 100_000,
        time_check_interval: int = 1024,
        name: str | None = None,
    ) -> None:
        if max_depth < 1:
            raise ValueError(f"max_depth must be >= 1, got {max_depth}")
        if time_limit_ms is not None and time_limit_ms <= 0:
            raise ValueError(f"time_limit_ms must be > 0 or None, got {time_limit_ms}")
        if time_check_interval < 1:
            raise ValueError(f"time_check_interval must be >= 1, got {time_check_interval}")

        self.evaluator = evaluator
        self.max_depth = max_depth
        self.time_limit_ms = time_limit_ms
        self.use_tt = use_tt
        self.use_ordering = use_ordering
        self.use_alpha_beta = use_alpha_beta
        self.max_tt_size = max_tt_size
        self.time_check_interval = time_check_interval
        self.name = name or f"AlphaBeta(d={max_depth})"

        self._tt: dict[int, _TTEntry] = {}
        self._nodes: int = 0
        self._tt_hits: int = 0
        self._cutoffs: int = 0
        self._deadline: float | None = None

    def clear_tt(self) -> None:
        """Clear the transposition table."""
        self._tt.clear()

    def _check_time(self) -> None:
        if (
            self._deadline is not None
            and (self._nodes % self.time_check_interval == 0)
            and time.perf_counter() >= self._deadline
        ):
            raise _SearchTimeout()

    def _order_actions(
        self,
        state: GameState,
        actions: list[Action],
        tt_move: Action | None,
    ) -> list[Action]:
        if not self.use_ordering:
            return actions

        free_pyramid: set[tuple[int, int]] = set()
        free_fringe_rows: set[int] = set()
        for cap in state.caps:
            if cap.location == CapLocation.FREE_IN_PYRAMID:
                assert cap.row is not None and cap.col is not None
                free_pyramid.add((cap.row, cap.col))
            elif cap.location == CapLocation.FREE_FRINGE:
                assert cap.row is not None
                free_fringe_rows.add(cap.row)

        span = state.span
        center_weight = float(span)

        def key(action: Action) -> tuple[int, int, float]:
            if tt_move is not None and action == tt_move:
                return (0, 0, 0.0)
            atype = action.action_type
            if atype == ActionType.PLACE_BRICK:
                assert action.row is not None and action.col is not None
                r, c = action.row, action.col
                center_dist = abs(c - (span - r - 1) * 0.5) / center_weight
                if (r, c) in free_pyramid:
                    return (1, -r, center_dist)
                if r in free_fringe_rows:
                    return (2, -r, center_dist)
                return (4, -r, center_dist)
            if atype == ActionType.PLACE_BRICK_WITH_CAP:
                assert action.row is not None and action.col is not None
                r, c = action.row, action.col
                center_dist = abs(c - (span - r - 1) * 0.5) / center_weight
                return (3, -r, center_dist)
            # RETRIEVE_CAP last unless forced.
            return (5, 0, 0.0)

        return sorted(actions, key=key)

    def _store_tt(
        self,
        zhash: int,
        depth: int,
        flag: int,
        score: float,
        ply: int,
        best_move: Action | None,
    ) -> None:
        if not self.use_tt or self.max_tt_size <= 0:
            return
        existing = self._tt.get(zhash)
        if existing is not None and existing.depth > depth and flag != _TT_EXACT:
            return
        if existing is None and len(self._tt) >= self.max_tt_size:
            self._tt.clear()
        self._tt[zhash] = _TTEntry(
            depth=depth,
            flag=flag,
            score=_to_tt_score(score, ply),
            best_move=best_move,
        )

    def _negamax(
        self,
        game: Game,
        state: GameState,
        depth: int,
        alpha: float,
        beta: float,
    ) -> float:
        self._nodes += 1
        self._check_time()

        term = terminal_score(state, state.turn)
        if term is not None:
            return term

        if depth <= 0:
            return self.evaluator.evaluate(game, state, state.turn)

        orig_alpha = alpha
        zhash = state.zobrist_hash
        tt_move: Action | None = None

        if self.use_tt:
            entry = self._tt.get(zhash)
            if entry is not None:
                tt_move = entry.best_move
                if entry.depth >= depth:
                    tt_score = _from_tt_score(entry.score, state.ply)
                    if entry.flag == _TT_EXACT:
                        self._tt_hits += 1
                        return tt_score
                    if self.use_alpha_beta:
                        if entry.flag == _TT_LOWER and tt_score >= beta:
                            self._tt_hits += 1
                            return tt_score
                        if entry.flag == _TT_UPPER and tt_score <= alpha:
                            self._tt_hits += 1
                            return tt_score
                        if entry.flag == _TT_LOWER and tt_score > alpha:
                            alpha = tt_score
                        elif entry.flag == _TT_UPPER and tt_score < beta:
                            beta = tt_score
                        if alpha >= beta:
                            self._tt_hits += 1
                            return tt_score

        actions = game.legal_actions(state)
        if not actions:
            # Should already have been caught by terminal_score, defensive guard.
            return self.evaluator.evaluate(game, state, state.turn)

        ordered = self._order_actions(state, actions, tt_move)
        best_score = -math.inf
        best_move: Action | None = ordered[0]

        for action in ordered:
            tok = game.apply_move(state, action)
            try:
                score = -self._negamax(game, state, depth - 1, -beta, -alpha)
            finally:
                game.undo_move(state, tok)

            if score > best_score:
                best_score = score
                best_move = action
            if self.use_alpha_beta:
                if score > alpha:
                    alpha = score
                if alpha >= beta:
                    self._cutoffs += 1
                    break

        if self.use_alpha_beta:
            if best_score <= orig_alpha:
                flag = _TT_UPPER
            elif best_score >= beta:
                flag = _TT_LOWER
            else:
                flag = _TT_EXACT
        else:
            flag = _TT_EXACT

        self._store_tt(zhash, depth, flag, best_score, state.ply, best_move)
        return best_score

    def _search_root(
        self,
        game: Game,
        state: GameState,
        depth: int,
        actions: list[Action],
        prev_best: Action | None,
    ) -> tuple[Action, float]:
        ordered = self._order_actions(state, actions, prev_best)
        alpha = -math.inf
        beta = math.inf
        best_action = ordered[0]
        best_score = -math.inf

        for action in ordered:
            tok = game.apply_move(state, action)
            try:
                score = -self._negamax(game, state, depth - 1, -beta, -alpha)
            finally:
                game.undo_move(state, tok)

            if score > best_score:
                best_score = score
                best_action = action
            if self.use_alpha_beta and score > alpha:
                alpha = score

        self._store_tt(
            state.zobrist_hash, depth, _TT_EXACT, best_score, state.ply, best_action
        )
        return best_action, best_score

    def select_action(self, game: Game, state: GameState) -> tuple[Action, SearchStats]:
        if state.status != GameStatus.ONGOING:
            raise ValueError("Cannot select an action from a terminal state")

        actions = game.legal_actions(state)
        if not actions:
            raise ValueError("No legal actions available")

        t0 = time.perf_counter()
        self._nodes = 0
        self._tt_hits = 0
        self._cutoffs = 0
        self._deadline = (
            t0 + self.time_limit_ms / 1000.0 if self.time_limit_ms is not None else None
        )

        # Keep an ordered fallback in case time runs out during depth 1.
        tt_move = None
        if self.use_tt:
            entry = self._tt.get(state.zobrist_hash)
            if entry is not None:
                tt_move = entry.best_move
        initial_order = self._order_actions(state, actions, tt_move)

        best_action = initial_order[0]
        best_score = 0.0
        completed_depth = 0
        timed_out = False
        aborted_depth: int | None = None

        # Work on a local copy so caller's state is guaranteed untouched.
        work_state = state.copy()

        for depth in range(1, self.max_depth + 1):
            try:
                action, score = self._search_root(
                    game, work_state, depth, actions, best_action if completed_depth > 0 else None
                )
            except _SearchTimeout:
                timed_out = True
                aborted_depth = depth
                break

            best_action = action
            best_score = score
            completed_depth = depth

            # Stop early if a forced win is already found.
            if best_score > _MATE_THRESHOLD:
                break

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        stats = SearchStats(
            nodes=self._nodes,
            depth=completed_depth,
            elapsed_ms=elapsed_ms,
            score=best_score,
            tt_hits=self._tt_hits,
            cutoffs=self._cutoffs,
            extra={
                "timed_out": timed_out,
                "aborted_depth": aborted_depth,
                "use_tt": self.use_tt,
                "use_ordering": self.use_ordering,
                "use_alpha_beta": self.use_alpha_beta,
            },
        )
        return best_action, stats
