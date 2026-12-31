"""Interactive terminal demo for Metrason supporting HvH, HvAI, and AIvAI modes."""

from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path

from metrason.agents import Agent, AlphaBetaAgent, GreedyAgent, RandomAgent
from metrason.env import Env
from metrason.evals import Evaluator, HeuristicEval, JsonLinearEval
from metrason.types import Action, ActionType, GameConfig, GameStatus, Player

AGENT_CHOICES: tuple[str, ...] = (
    "random",
    "greedy-heuristic",
    "greedy-ridge",
    "ab-heuristic",
    "ab-ridge",
)


def default_model_path() -> Path:
    """Resolve the bundled ridge_v1.json model relative to the package root."""
    return Path(__file__).resolve().parents[2] / "models" / "ridge_v1.json"


def format_action(action: Action) -> str:
    """Render an Action concisely for CLI display."""
    if action.action_type == ActionType.PLACE_BRICK:
        return f"brick({action.row}, {action.col})"
    if action.action_type == ActionType.PLACE_BRICK_WITH_CAP:
        return f"brick+cap({action.row}, {action.col})"
    return f"retrieve(cap={action.cap_id})"


def parse_human_action(raw: str, legal_actions: Sequence[Action]) -> Action | None:
    """Parse user input into a matching legal Action, or return None if invalid.

    Accepted formats:
      - Integer index into legal_actions (e.g. `0`, `3`)
      - `r c` or `b r c` / `brick r c`  -> PLACE_BRICK(r, c)
      - `c r c` or `cap r c`            -> PLACE_BRICK_WITH_CAP(r, c)
      - `r id` / `ret id` / `retrieve id` -> RETRIEVE_CAP(id)
    """
    text = raw.strip().lower()
    if not text:
        return None
    parts = text.split()

    candidate: Action | None = None
    if len(parts) == 1 and parts[0].isdigit():
        idx = int(parts[0])
        if 0 <= idx < len(legal_actions):
            return legal_actions[idx]
        return None

    if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
        candidate = Action.place_brick(int(parts[0]), int(parts[1]))
    elif len(parts) == 2 and parts[0] in ("ret", "retrieve") and parts[1].isdigit():
        candidate = Action.retrieve_cap(int(parts[1]))
    elif (
        len(parts) == 3
        and parts[0] in ("b", "brick")
        and parts[1].isdigit()
        and parts[2].isdigit()
    ):
        candidate = Action.place_brick(int(parts[1]), int(parts[2]))
    elif len(parts) == 3 and parts[0] in ("c", "cap") and parts[1].isdigit() and parts[2].isdigit():
        candidate = Action.place_brick_with_cap(int(parts[1]), int(parts[2]))
    elif len(parts) == 2 and parts[0] == "r" and parts[1].isdigit():
        candidate = Action.retrieve_cap(int(parts[1]))

    if candidate is not None and candidate in legal_actions:
        return candidate
    return None


def build_agent(
    spec: str,
    *,
    depth: int = 3,
    time_limit_ms: float | None = 500.0,
    seed: int = 42,
    model_path: Path | None = None,
) -> Agent:
    """Instantiate an Agent from a CLI name specification."""
    if spec == "random":
        return RandomAgent(seed=seed, name="Random")

    if spec in ("greedy-ridge", "ab-ridge"):
        path = model_path if model_path is not None else default_model_path()
        if not path.exists():
            raise FileNotFoundError(f"ML model file not found: {path}")
        ev: Evaluator = JsonLinearEval.from_json(path)
        ev_label = "Ridge_v1"
    else:
        ev = HeuristicEval()
        ev_label = "Heuristic"

    if spec.startswith("greedy-"):
        return GreedyAgent(ev, seed=seed, name=f"Greedy({ev_label})")
    if spec.startswith("ab-"):
        return AlphaBetaAgent(
            ev,
            max_depth=depth,
            time_limit_ms=time_limit_ms,
            name=f"AB({ev_label},d={depth})",
        )
    raise ValueError(f"Unknown agent {spec!r}; choose from {AGENT_CHOICES}")


def _print_help(out_fn: Callable[[str], None] = print) -> None:
    out_fn(
        "Commands:\n"
        "  <index>         pick legal move by listed number (e.g. 0)\n"
        "  <row> <col>     place brick at (row, col)\n"
        "  b <row> <col>   place brick at (row, col)\n"
        "  c <row> <col>   place brick with reserve cap at (row, col)\n"
        "  ret <cap_id>    retrieve one of your caps from the wall\n"
        "  board           reprint board\n"
        "  help            show this help\n"
        "  quit            exit game\n"
    )


def _prompt_human(
    env: Env,
    input_fn: Callable[[str], str],
    out_fn: Callable[[str], None],
) -> Action | None:
    legal = env.legal_actions()
    state = env.state
    assert state is not None
    if not env.game.has_legal_brick_move(state):
        out_fn("Notice: no legal brick moves — you must retrieve one of your caps!")

    formatted = ", ".join(f"[{i}] {format_action(a)}" for i, a in enumerate(legal))
    out_fn(f"Legal moves: {formatted}")

    while True:
        try:
            raw = input_fn("Your move (index, 'r c', 'c r c', 'ret id', 'help', 'quit'): ")
        except EOFError:
            return None
        cmd = raw.strip().lower()
        if cmd in ("q", "quit", "exit"):
            return None
        if cmd == "help":
            _print_help(out_fn)
            continue
        if cmd == "board":
            out_fn(env.render_ascii(show_legal=True))
            continue
        action = parse_human_action(raw, legal)
        if action is not None:
            return action
        out_fn("Invalid or illegal move. Type 'help' or enter a listed index.")


def run_cli_game(
    *,
    mode: str,
    config: GameConfig,
    orange_spec: str,
    rose_spec: str,
    human_color: str,
    depth: int,
    time_limit_ms: float | None,
    seed: int,
    max_plies: int,
    delay_sec: float,
    model_path: Path | None,
    input_fn: Callable[[str], str] = input,
    out_fn: Callable[[str], None] = print,
) -> int:
    """Run an interactive or automated Metrason match in the terminal."""
    env = Env(config)
    env.reset(seed=seed)

    players: list[Agent | None] = [None, None]
    if mode == "hvh":
        players = [None, None]
    elif mode == "hvai":
        h_idx = 0 if human_color == "orange" else 1
        ai_spec = rose_spec if h_idx == 0 else orange_spec
        players[1 - h_idx] = build_agent(
            ai_spec,
            depth=depth,
            time_limit_ms=time_limit_ms,
            seed=seed + 100,
            model_path=model_path,
        )
    elif mode == "aivai":
        players[0] = build_agent(
            orange_spec,
            depth=depth,
            time_limit_ms=time_limit_ms,
            seed=seed + 10,
            model_path=model_path,
        )
        players[1] = build_agent(
            rose_spec,
            depth=depth,
            time_limit_ms=time_limit_ms,
            seed=seed + 20,
            model_path=model_path,
        )
    else:
        raise ValueError(f"Unknown mode {mode!r}")

    out_fn(
        f"=== Metrason CLI ({mode.upper()}) | span={config.span}, ncaps={config.ncaps}, "
        f"spawn={config.cap_spawn}, seed={seed} ==="
    )

    state = env.state
    assert state is not None
    while state.status == GameStatus.ONGOING and state.ply < max_plies:
        out_fn("")
        out_fn(env.render_ascii(show_legal=(players[state.turn] is None)))

        turn_name = "ORANGE" if state.turn == Player.ORANGE else "ROSE"
        agent = players[state.turn]
        if agent is None:
            action = _prompt_human(env, input_fn=input_fn, out_fn=out_fn)
            if action is None:
                out_fn("Game aborted by user.")
                return 0
            out_fn(f"{turn_name} (Human) -> {format_action(action)}")
        else:
            action, stats = agent.select_action(env.game, state.copy())
            out_fn(
                f"{turn_name} ({agent.name}) -> {format_action(action)} "
                f"[d={stats.depth}, nodes={stats.nodes}, "
                f"score={stats.score:+.2f}, {stats.elapsed_ms:.1f}ms]"
            )
            if delay_sec > 0:
                time.sleep(delay_sec)

        res = env.step(action)
        state = res.state

    out_fn("")
    out_fn(env.render_ascii())
    if state.status == GameStatus.WIN_ORANGE:
        out_fn(f"Result: ORANGE wins! (reason: {state.end_reason}, plies: {state.ply})")
    elif state.status == GameStatus.WIN_ROSE:
        out_fn(f"Result: ROSE wins! (reason: {state.end_reason}, plies: {state.ply})")
    elif state.status == GameStatus.DRAW:
        out_fn(f"Result: DRAW! (reason: {state.end_reason}, plies: {state.ply})")
    else:
        out_fn(f"Stopped at max_plies={max_plies}.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="metrason",
        description="Interactive CLI demo for Metrason (HvH, HvAI, AIvAI).",
    )
    parser.add_argument(
        "--mode",
        choices=("hvh", "hvai", "aivai"),
        default="hvai",
        help="Game mode (default: hvai).",
    )
    parser.add_argument(
        "--human-color",
        choices=("orange", "rose"),
        default="orange",
        help="Human color in hvai mode (default: orange).",
    )
    parser.add_argument(
        "--orange",
        choices=AGENT_CHOICES,
        default="ab-ridge",
        help="AI agent for Orange (default: ab-ridge).",
    )
    parser.add_argument(
        "--rose",
        choices=AGENT_CHOICES,
        default="ab-ridge",
        help="AI agent for Rose (default: ab-ridge).",
    )
    parser.add_argument("--depth", type=int, default=3, help="Alpha-Beta max depth (default: 3).")
    parser.add_argument(
        "--time-limit-ms",
        type=float,
        default=500.0,
        help="Alpha-Beta per-move time limit in ms (default: 500).",
    )
    parser.add_argument("--span", type=int, default=15, help="Ground width span (default: 15).")
    parser.add_argument("--ncaps", type=int, default=3, help="Number of caps (default: 3).")
    parser.add_argument(
        "--spawn",
        choices=("classic_random", "symmetric_mirror"),
        default="classic_random",
        help="Initial cap spawn strategy.",
    )
    parser.add_argument(
        "--winner-rule",
        choices=("standard", "caps_tiebreak"),
        default="caps_tiebreak",
        help="Winner resolution rule (default: caps_tiebreak).",
    )
    parser.add_argument(
        "--filter",
        dest="move_filters",
        action="append",
        default=None,
        help="Move filter hook name (repeatable; defaults to no_cap_on_ground).",
    )
    parser.add_argument(
        "--classic",
        action="store_true",
        help="Use classic PDF rules (standard winner rule, no row-0 cap filter).",
    )
    parser.add_argument("--seed", type=int, default=42, help="Game RNG seed (default: 42).")
    parser.add_argument("--max-plies", type=int, default=300, help="Safety max plies per game.")
    parser.add_argument("--delay", type=float, default=0.0, help="Pause between AI turns (sec).")
    parser.add_argument("--model", type=Path, default=None, help="Path to JSON ML model weights.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.classic:
        winner_rule = "standard"
        move_filters: tuple[str, ...] = ()
    else:
        winner_rule = args.winner_rule
        move_filters = (
            ("no_cap_on_ground",)
            if args.move_filters is None
            else tuple(args.move_filters)
        )
    config = GameConfig(
        span=args.span,
        ncaps=args.ncaps,
        cap_spawn=args.spawn,
        winner_rule=winner_rule,
        move_filters=move_filters,
    )
    return run_cli_game(
        mode=args.mode,
        config=config,
        orange_spec=args.orange,
        rose_spec=args.rose,
        human_color=args.human_color,
        depth=args.depth,
        time_limit_ms=args.time_limit_ms,
        seed=args.seed,
        max_plies=args.max_plies,
        delay_sec=args.delay,
        model_path=args.model,
    )


if __name__ == "__main__":
    sys.exit(main())
