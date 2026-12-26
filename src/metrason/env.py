"""Simulation environment wrapper and ASCII renderer for Metrason.

Dependency boundary: Env wraps Game. It never imports agents or evaluators.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from metrason.game import Game
from metrason.state import GameState
from metrason.types import Action, ActionType, CapLocation, GameConfig, GameStatus, Player

ActionPolicy = Callable[[Game, GameState], Action]


@dataclass(frozen=True)
class StepResult:
    """Result returned by Env.step."""

    state: GameState
    done: bool
    reward: float  # +1.0 win, -1.0 loss, 0.0 draw/ongoing from actor's perspective
    status: GameStatus
    end_reason: str | None
    action: Action
    actor: int
    info: dict[str, object] = field(default_factory=dict)


@dataclass
class MatchRecord:
    """Complete deterministic record of a single simulated match."""

    seed: int | None
    status: GameStatus
    end_reason: str | None
    winner: int | None  # 0 (ORANGE), 1 (ROSE), or None (draw/unfinished)
    plies: int
    actions: list[Action]
    final_state: GameState
    move_times_ms: list[float]


def _winner_from_status(status: GameStatus) -> int | None:
    if status == GameStatus.WIN_ORANGE:
        return int(Player.ORANGE)
    if status == GameStatus.WIN_ROSE:
        return int(Player.ROSE)
    return None


def _reward_for_actor(status: GameStatus, actor: int) -> float:
    winner = _winner_from_status(status)
    if winner is None:
        return 0.0
    return 1.0 if winner == actor else -1.0


class Env:
    """Episode simulation wrapper around Game with replay and ASCII rendering."""

    def __init__(self, config: GameConfig | None = None, game: Game | None = None) -> None:
        if game is not None and config is not None:
            raise ValueError("Pass either config or game, not both")
        self.game: Game = game if game is not None else Game(config)
        self.config: GameConfig = self.game.config
        self.state: GameState | None = None
        self.seed: int | None = None
        self.history: list[Action] = []

    def _require_state(self) -> GameState:
        if self.state is None:
            raise RuntimeError("Environment must be reset() before use")
        return self.state

    def reset(self, seed: int | None = None) -> GameState:
        """Start a new episode and return a copy of the initial GameState."""
        self.seed = seed
        self.state = self.game.new_state(seed=seed)
        self.history = []
        return self.state.copy()

    def legal_actions(self) -> list[Action]:
        """Return legal actions for the active player in the current episode state."""
        return self.game.legal_actions(self._require_state())

    def step(self, action: Action) -> StepResult:
        """Apply action to the current episode and return a StepResult."""
        state = self._require_state()
        actor = state.turn
        self.game.apply_move(state, action)
        self.history.append(action)

        done = state.status != GameStatus.ONGOING
        reward = _reward_for_actor(state.status, actor)
        legal_count = 0 if done else len(self.game.legal_actions(state))
        return StepResult(
            state=state.copy(),
            done=done,
            reward=reward,
            status=state.status,
            end_reason=state.end_reason,
            action=action,
            actor=actor,
            info={
                "ply": state.ply,
                "turn": state.turn,
                "legal_count": legal_count,
            },
        )

    def play_match(
        self,
        policy0: ActionPolicy,
        policy1: ActionPolicy,
        seed: int | None = None,
        max_plies: int = 1000,
    ) -> MatchRecord:
        """Run a full match between two decoupled policy callables (game, state) -> Action."""
        if max_plies < 1:
            raise ValueError(f"max_plies must be >= 1, got {max_plies}")

        self.reset(seed=seed)
        state = self._require_state()
        policies = (policy0, policy1)
        move_times_ms: list[float] = []

        while state.status == GameStatus.ONGOING and state.ply < max_plies:
            actor = state.turn
            t0 = time.perf_counter()
            action = policies[actor](self.game, state.copy())
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            move_times_ms.append(elapsed_ms)
            self.step(action)

        return MatchRecord(
            seed=seed,
            status=state.status,
            end_reason=state.end_reason,
            winner=_winner_from_status(state.status),
            plies=state.ply,
            actions=self.history.copy(),
            final_state=state.copy(),
            move_times_ms=move_times_ms,
        )

    def replay(self, actions: Sequence[Action], seed: int | None = None) -> GameState:
        """Deterministically replay a sequence of actions from the given seed."""
        self.reset(seed=seed)
        for action in actions:
            self.step(action)
        return self._require_state().copy()

    def render_ascii(self, state: GameState | None = None, *, show_legal: bool = False) -> str:
        """Render a human-readable ASCII pyramid view of the board."""
        st = state if state is not None else self._require_state()
        span = st.span
        turn_name = "ORANGE" if st.turn == Player.ORANGE else "ROSE"
        owned_o = st.caps_owned(Player.ORANGE)
        owned_r = st.caps_owned(Player.ROSE)
        status_text = st.status.name
        if st.end_reason:
            status_text = f"{status_text} ({st.end_reason})"

        lines: list[str] = [
            f"Turn: {turn_name} | Ply: {st.ply} | Status: {status_text}",
            f"Caps Owned: O={owned_o} R={owned_r} | Reserve: O={st.reserve[0]} R={st.reserve[1]}",
        ]

        # Index wall caps, free in-pyramid caps, and fringe caps for rendering.
        wall_caps: dict[tuple[int, int], int] = {}
        free_pyramid_caps: dict[tuple[int, int], int] = {}
        fringe_left: dict[int, list[int]] = {}
        fringe_right: dict[int, list[int]] = {}
        for cap in st.caps:
            if cap.location == CapLocation.ON_WALL:
                assert cap.row is not None and cap.col is not None
                wall_caps[(cap.row, cap.col)] = cap.cap_id
            elif cap.location == CapLocation.FREE_IN_PYRAMID:
                assert cap.row is not None and cap.col is not None
                free_pyramid_caps[(cap.row, cap.col)] = cap.cap_id
            elif cap.location == CapLocation.FREE_FRINGE:
                assert cap.row is not None and cap.side is not None
                target = fringe_left if cap.side == "left" else fringe_right
                target.setdefault(cap.row, []).append(cap.cap_id)

        legal_slots: set[tuple[int, int]] = set()
        if show_legal and st.status == GameStatus.ONGOING:
            for act in self.game.legal_actions(st):
                if act.action_type in (ActionType.PLACE_BRICK, ActionType.PLACE_BRICK_WITH_CAP):
                    assert act.row is not None and act.col is not None
                    legal_slots.add((act.row, act.col))

        row_label_w = len(f"r{span - 1}")
        has_left_fringe = bool(fringe_left)
        left_margin_w = 5 if has_left_fringe else 0

        for row in range(span - 1, -1, -1):
            label = f"r{row}".rjust(row_label_w)
            left_tag = ""
            if has_left_fringe:
                ids = fringe_left.get(row, [])
                left_tag = f"f{ids[0]} ".rjust(left_margin_w) if ids else " " * left_margin_w

            indent = " " * (row * 2)
            cells: list[str] = []
            for col in range(span - row):
                pos = (row, col)
                if pos in st.bricks:
                    owner = st.bricks[pos]
                    ch = "O" if owner == Player.ORANGE else "R"
                    if pos in wall_caps:
                        cells.append(f"[{ch}{wall_caps[pos]}]")
                    else:
                        cells.append(f"[{ch} ]")
                elif pos in free_pyramid_caps:
                    cells.append(f"[c{free_pyramid_caps[pos]}]")
                elif pos in legal_slots:
                    cells.append("[+ ]")
                else:
                    cells.append("[  ]")

            right_ids = fringe_right.get(row, [])
            right_tag = f"  f{','.join(str(i) for i in right_ids)}" if right_ids else ""
            lines.append(f"{label} {left_tag}{indent}{''.join(cells)}{right_tag}")

        # Ground column indices.
        col_header = "".join(f" {col:<2d} " for col in range(span))
        prefix = " " * (row_label_w + 1 + left_margin_w)
        lines.append(f"{prefix}{col_header}")
        return "\n".join(lines)
