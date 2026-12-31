"""JSON-friendly facade for running Metrason inside Pyodide (or any thin frontend).

Pure Python stdlib only. Never imports Env or external packages.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from metrason.agents import Agent, AlphaBetaAgent, GreedyAgent, RandomAgent, SearchStats
from metrason.evals import Evaluator, HeuristicEval, JsonLinearEval
from metrason.game import Game
from metrason.rules import MOVE_FILTERS, SPAWN_STRATEGIES, WINNER_RULES
from metrason.state import GameState
from metrason.types import Action, ActionType, CapLocation, GameConfig, GameStatus, Player

AGENT_SPECS: tuple[str, ...] = (
    "random",
    "greedy-heuristic",
    "greedy-ridge",
    "ab-heuristic",
    "ab-ridge",
)


@dataclass
class _Session:
    game: Game
    state: GameState
    seed: int | None
    last_action: dict[str, Any] | None = None
    last_stats: dict[str, Any] | None = None


_SESSIONS: dict[str, _Session] = {}
_CACHED_RIDGE_EVAL: dict[str, JsonLinearEval] = {}


def _action_to_dict(action: Action) -> dict[str, Any]:
    return {
        "action_type": action.action_type.value,
        "row": action.row,
        "col": action.col,
        "cap_id": action.cap_id,
    }


def _action_from_dict(data: dict[str, Any]) -> Action:
    atype = ActionType(data["action_type"])
    return Action(
        action_type=atype,
        row=int(data["row"]) if data.get("row") is not None else None,
        col=int(data["col"]) if data.get("col") is not None else None,
        cap_id=int(data["cap_id"]) if data.get("cap_id") is not None else None,
    )


def _stats_to_dict(stats: SearchStats) -> dict[str, Any]:
    return {
        "nodes": stats.nodes,
        "depth": stats.depth,
        "elapsed_ms": round(stats.elapsed_ms, 2),
        "score": round(stats.score, 3),
        "tt_hits": stats.tt_hits,
        "cutoffs": stats.cutoffs,
        "extra": dict(stats.extra),
    }


def _config_from_dict(data: dict[str, Any] | None) -> GameConfig:
    if not data:
        return GameConfig()
    fixed_caps_raw = data.get("fixed_caps") or []
    fixed_caps = tuple((int(item[0]), item[1]) for item in fixed_caps_raw)
    return GameConfig(
        span=int(data.get("span", 15)),
        ncaps=int(data.get("ncaps", 3)),
        cap_spawn=str(data.get("cap_spawn", "classic_random")),
        fixed_caps=fixed_caps,
        max_consecutive_retrievals=(
            None
            if data.get("max_consecutive_retrievals", 20) is None
            else int(data.get("max_consecutive_retrievals", 20))
        ),
        allow_repetition_draw=bool(data.get("allow_repetition_draw", True)),
        move_filters=(
            ("no_cap_on_ground",)
            if "move_filters" not in data
            else tuple(str(x) for x in (data.get("move_filters") or ()))
        ),
        end_conditions=tuple(str(x) for x in (data.get("end_conditions") or ())),
        winner_rule=str(data.get("winner_rule", "caps_tiebreak")),
    )


def _serialize_session(session: _Session) -> dict[str, Any]:
    game = session.game
    state = session.state
    legal = game.legal_actions(state)
    has_brick = state.status == GameStatus.ONGOING and game.has_legal_brick_move(state)
    brick_counts = [
        sum(rc[Player.ORANGE] for rc in state.row_counts),
        sum(rc[Player.ROSE] for rc in state.row_counts),
    ]
    return {
        "span": state.span,
        "ncaps": game.ncaps,
        "turn": int(state.turn),
        "ply": state.ply,
        "status": state.status.name,
        "end_reason": state.end_reason,
        "max_row": state.max_row,
        "reserve": [state.reserve[0], state.reserve[1]],
        "caps_owned": [
            state.caps_owned(Player.ORANGE),
            state.caps_owned(Player.ROSE),
        ],
        "brick_counts": brick_counts,
        "has_legal_brick_move": has_brick,
        "must_retrieve_cap": state.status == GameStatus.ONGOING and not has_brick,
        "blocked_slots": list(state.blocked),
        "bricks": [
            {"row": row, "col": col, "owner": int(owner)}
            for (row, col), owner in state.bricks.items()
        ],
        "caps": [
            {
                "cap_id": cap.cap_id,
                "owner": int(cap.owner),
                "location": cap.location.value,
                "row": cap.row,
                "col": cap.col,
                "side": cap.side,
            }
            for cap in state.caps
        ],
        "legal_actions": [_action_to_dict(a) for a in legal],
        "last_action": session.last_action,
        "last_stats": session.last_stats,
        "seed": session.seed,
        "config": {
            "span": game.config.span,
            "ncaps": game.config.ncaps,
            "cap_spawn": game.config.cap_spawn,
            "winner_rule": game.config.winner_rule,
            "move_filters": list(game.config.move_filters),
        },
        "stalemate_leader": (
            int(leader)
            if isinstance((leader := game.row_leader(state)), int)
            else leader
        ),
        "free_cap_count": sum(
            1
            for cap in state.caps
            if cap.location in (CapLocation.FREE_IN_PYRAMID, CapLocation.FREE_FRINGE)
        ),
    }


def _get_session(session_id: str) -> _Session:
    session = _SESSIONS.get(session_id)
    if session is None:
        raise KeyError(f"Unknown session {session_id!r}; call new_game first")
    return session


def _resolve_ridge_eval(model_json: str | None = None, model_path: str | None = None) -> Evaluator:
    if model_json is not None:
        cached = _CACHED_RIDGE_EVAL.get(model_json)
        if cached is None:
            cached = JsonLinearEval.from_dict(json.loads(model_json))
            _CACHED_RIDGE_EVAL[model_json] = cached
        return cached
    candidate = (
        Path(model_path)
        if model_path is not None
        else Path(__file__).resolve().parents[2] / "models" / "ridge_v1.json"
    )
    return JsonLinearEval.from_json(candidate)


def _build_agent(
    agent_spec: str,
    *,
    depth: int,
    time_limit_ms: float | None,
    seed: int,
    model_json: str | None = None,
    model_path: str | None = None,
) -> Agent:
    if agent_spec == "random":
        return RandomAgent(seed=seed, name="Random")

    if agent_spec in ("greedy-ridge", "ab-ridge"):
        ev: Evaluator = _resolve_ridge_eval(model_json=model_json, model_path=model_path)
        ev_label = "Ridge_v1"
    else:
        ev = HeuristicEval()
        ev_label = "Heuristic"

    if agent_spec.startswith("greedy-"):
        return GreedyAgent(ev, seed=seed, name=f"Greedy({ev_label})")
    if agent_spec.startswith("ab-"):
        return AlphaBetaAgent(
            ev,
            max_depth=max(1, int(depth)),
            time_limit_ms=time_limit_ms,
            name=f"AB({ev_label},d={depth})",
        )
    raise ValueError(f"Unknown agent_spec {agent_spec!r}; valid: {AGENT_SPECS}")


def list_options() -> dict[str, Any]:
    """Return available agents and pluggable config hook options."""
    return {
        "agents": list(AGENT_SPECS),
        "spawn_strategies": [k for k in sorted(SPAWN_STRATEGIES) if k != "fixed"],
        "winner_rules": [k for k in sorted(WINNER_RULES) if not k.startswith("_")],
        "move_filters": [k for k in sorted(MOVE_FILTERS) if not k.startswith("_")],
    }


def new_game(
    config_dict: dict[str, Any] | None = None,
    seed: int | None = None,
    session_id: str = "default",
) -> dict[str, Any]:
    """Initialize a new Metrason game session and return its JSON state snapshot."""
    config = _config_from_dict(config_dict)
    game = Game(config)
    state = game.new_state(seed=seed)
    session = _Session(game=game, state=state, seed=seed)
    _SESSIONS[session_id] = session
    return _serialize_session(session)


def get_state(session_id: str = "default") -> dict[str, Any]:
    """Return the current JSON state snapshot for session_id."""
    return _serialize_session(_get_session(session_id))


def apply_action(
    action_dict: dict[str, Any],
    session_id: str = "default",
) -> dict[str, Any]:
    """Apply a human/external action dict to the session and return updated state."""
    session = _get_session(session_id)
    action = _action_from_dict(action_dict)
    session.game.apply_move(session.state, action)
    session.last_action = _action_to_dict(action)
    session.last_stats = None
    return _serialize_session(session)


def ai_move(
    agent_spec: str = "ab-ridge",
    depth: int = 3,
    time_limit_ms: float | None = 400.0,
    seed: int = 42,
    model_json: str | None = None,
    model_path: str | None = None,
    session_id: str = "default",
) -> dict[str, Any]:
    """Compute and apply one AI move for the active player, returning action, stats, and state."""
    session = _get_session(session_id)
    if session.state.status != GameStatus.ONGOING:
        raise ValueError("Cannot compute AI move on a terminal state")

    agent = _build_agent(
        agent_spec,
        depth=depth,
        time_limit_ms=time_limit_ms,
        seed=seed,
        model_json=model_json,
        model_path=model_path,
    )
    action, stats = agent.select_action(session.game, session.state.copy())
    session.game.apply_move(session.state, action)
    action_dict = _action_to_dict(action)
    stats_dict = _stats_to_dict(stats)
    stats_dict["agent"] = agent.name
    session.last_action = action_dict
    session.last_stats = stats_dict
    return {
        "action": action_dict,
        "stats": stats_dict,
        "state": _serialize_session(session),
    }


def json_call(fn_name: str, payload_json: str = "{}") -> str:
    """Single string-in/string-out dispatcher convenient for Pyodide JS calls."""
    payload = json.loads(payload_json) if payload_json else {}
    if fn_name == "list_options":
        result: Any = list_options()
    elif fn_name == "new_game":
        result = new_game(
            config_dict=payload.get("config"),
            seed=payload.get("seed"),
            session_id=payload.get("session_id", "default"),
        )
    elif fn_name == "get_state":
        result = get_state(session_id=payload.get("session_id", "default"))
    elif fn_name == "apply_action":
        result = apply_action(
            action_dict=payload["action"],
            session_id=payload.get("session_id", "default"),
        )
    elif fn_name == "ai_move":
        result = ai_move(
            agent_spec=payload.get("agent_spec", "ab-ridge"),
            depth=int(payload.get("depth", 3)),
            time_limit_ms=payload.get("time_limit_ms", 400.0),
            seed=int(payload.get("seed", 42)),
            model_json=payload.get("model_json"),
            model_path=payload.get("model_path"),
            session_id=payload.get("session_id", "default"),
        )
    else:
        raise ValueError(f"Unknown bridge command {fn_name!r}")
    return json.dumps(result)
