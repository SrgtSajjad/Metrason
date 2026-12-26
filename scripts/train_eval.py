"""Self-play Ridge Regression trainer for Metrason linear evaluation weights.

Offline script (uses numpy; runtime inference via JsonLinearEval is pure stdlib).
"""

from __future__ import annotations

import argparse
import json
import math
import random
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from metrason import Game, GameConfig, GameStatus, Player
from metrason.agents import AlphaBetaAgent
from metrason.evals import FEATURE_NAMES, Evaluator, HeuristicEval, JsonLinearEval, extract_features

DEFAULT_ALPHAS: tuple[float, ...] = (0.01, 0.1, 1.0, 10.0, 100.0, 500.0)


@dataclass
class SelfPlaySample:
    """Single sampled mid-game position with perspective, features, and search score."""

    features: list[float]
    perspective: int
    search_score: float


@dataclass
class SelfPlayGame:
    """All samples collected from one self-play game plus its final outcome."""

    game_id: int
    winner: int | None  # 0 (ORANGE), 1 (ROSE), or None (draw)
    samples: list[SelfPlaySample]


def _outcome_for(winner: int | None, perspective: int) -> float:
    if winner is None:
        return 0.0
    return 1.0 if winner == perspective else -1.0


def generate_self_play_data(
    *,
    num_games: int,
    span: int = 15,
    ncaps: int = 3,
    depth: int = 2,
    epsilon: float = 0.15,
    max_plies: int = 140,
    seed: int = 42,
    evaluator: Evaluator | None = None,
    time_limit_ms: float | None = 120.0,
) -> list[SelfPlayGame]:
    """Play self-play games mixing classic_random and symmetric_mirror cap spawns."""
    rng = random.Random(seed)
    ev: Evaluator = evaluator if evaluator is not None else HeuristicEval()
    games: list[SelfPlayGame] = []

    for game_id in range(num_games):
        spawn = "classic_random" if game_id % 3 != 2 else "symmetric_mirror"
        cfg = GameConfig(span=span, ncaps=ncaps, cap_spawn=spawn)
        game = Game(cfg)
        state = game.new_state(seed=seed * 10_000 + game_id)
        agent = AlphaBetaAgent(ev, max_depth=depth, time_limit_ms=time_limit_ms)
        samples: list[SelfPlaySample] = []

        while state.status == GameStatus.ONGOING and state.ply < max_plies:
            actions = game.legal_actions(state)
            if not actions:
                break

            perspective = state.turn
            action, stats = agent.select_action(game, state)
            # Record sample from active player's perspective (skip pure opening ply 0).
            if state.ply >= 1:
                samples.append(
                    SelfPlaySample(
                        features=extract_features(game, state, perspective),
                        perspective=perspective,
                        search_score=float(stats.score),
                    )
                )

            if rng.random() < epsilon:
                chosen = rng.choice(actions)
            else:
                chosen = action
            game.apply_move(state, chosen)

        if state.status == GameStatus.WIN_ORANGE:
            winner: int | None = int(Player.ORANGE)
        elif state.status == GameStatus.WIN_ROSE:
            winner = int(Player.ROSE)
        else:
            winner = None

        games.append(SelfPlayGame(game_id=game_id, winner=winner, samples=samples))

    return games


def build_dataset(
    games: list[SelfPlayGame],
    *,
    blend_alpha: float = 0.7,
    score_scale: float = 25.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Convert a list of games into feature matrix X and anti-symmetric target vector y."""
    rows_x: list[list[float]] = []
    rows_y: list[float] = []

    for g in games:
        for s in g.samples:
            outcome = _outcome_for(g.winner, s.perspective)
            search_target = math.tanh(s.search_score / score_scale)
            target = blend_alpha * outcome + (1.0 - blend_alpha) * search_target
            rows_x.append(s.features)
            rows_y.append(target)

    return np.asarray(rows_x, dtype=np.float64), np.asarray(rows_y, dtype=np.float64)


def fit_ridge_closed_form(x: np.ndarray, y: np.ndarray, alpha: float) -> np.ndarray:
    """Solve zero-intercept Ridge Regression: w = (X^T X + alpha I)^-1 X^T y.

    Zero intercept preserves exact anti-symmetry eval(s, 0) == -eval(s, 1).
    """
    n_features = x.shape[1]
    reg = alpha * np.eye(n_features, dtype=np.float64)
    return np.linalg.solve(x.T @ x + reg, x.T @ y)


def train_ridge_model(
    games: list[SelfPlayGame],
    *,
    alphas: tuple[float, ...] = DEFAULT_ALPHAS,
    val_fraction: float = 0.2,
    blend_alpha: float = 0.7,
    score_scale: float = 25.0,
    output_scale: float = 10.0,
    seed: int = 42,
    extra_metadata: dict[str, object] | None = None,
) -> dict[str, object]:
    """Split games 80/20, sweep Ridge alpha, and return JSON-ready model dictionary."""
    if len(games) < 2:
        raise ValueError(f"Need at least 2 games for train/val split, got {len(games)}")

    rng = random.Random(seed)
    shuffled = list(games)
    rng.shuffle(shuffled)

    val_count = max(1, int(round(len(shuffled) * val_fraction)))
    val_count = min(val_count, len(shuffled) - 1)
    val_games = shuffled[:val_count]
    train_games = shuffled[val_count:]

    # Guarantee disjoint game IDs (zero state leakage).
    assert {g.game_id for g in train_games}.isdisjoint({g.game_id for g in val_games})

    x_train, y_train = build_dataset(train_games, blend_alpha=blend_alpha, score_scale=score_scale)
    x_val, y_val = build_dataset(val_games, blend_alpha=blend_alpha, score_scale=score_scale)

    if len(x_train) == 0 or len(x_val) == 0:
        raise ValueError("Empty train or validation sample matrix")

    sweep_results: list[dict[str, float]] = []
    best_alpha = alphas[0]
    best_mse = float("inf")
    best_weights: np.ndarray | None = None
    best_sign_acc = 0.0

    for alpha in alphas:
        w = fit_ridge_closed_form(x_train, y_train, alpha)
        pred_val = x_val @ w
        mse = float(np.mean((pred_val - y_val) ** 2))
        nonzero = np.abs(y_val) > 1e-6
        sign_acc = (
            float(np.mean(np.sign(pred_val[nonzero]) == np.sign(y_val[nonzero])))
            if np.any(nonzero)
            else 0.0
        )
        sweep_results.append({"alpha": float(alpha), "val_mse": mse, "val_sign_acc": sign_acc})
        if mse < best_mse:
            best_mse = mse
            best_alpha = float(alpha)
            best_weights = w
            best_sign_acc = sign_acc

    assert best_weights is not None
    metadata: dict[str, object] = {
        "train_games": len(train_games),
        "val_games": len(val_games),
        "train_samples": int(len(x_train)),
        "val_samples": int(len(x_val)),
        "alpha": best_alpha,
        "val_mse": round(best_mse, 6),
        "val_sign_acc": round(best_sign_acc, 4),
        "blend_alpha": blend_alpha,
        "score_scale": score_scale,
        "seed": seed,
        "fit_intercept": False,
        "alpha_sweep": [
            {
                "alpha": r["alpha"],
                "val_mse": round(r["val_mse"], 6),
                "val_sign_acc": round(r["val_sign_acc"], 4),
            }
            for r in sweep_results
        ],
    }
    if extra_metadata:
        metadata.update(extra_metadata)

    return {
        "version": 1,
        "model": "ridge_linear",
        "feature_names": list(FEATURE_NAMES),
        "weights": [round(float(val), 6) for val in best_weights],
        "bias": 0.0,
        "scale": float(output_scale),
        "metadata": metadata,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Train Metrason Ridge Regression evaluator.")
    parser.add_argument("--games", type=int, default=200, help="Number of self-play games.")
    parser.add_argument("--span", type=int, default=15, help="Board width span.")
    parser.add_argument("--ncaps", type=int, default=3, help="Number of caps.")
    parser.add_argument("--depth", type=int, default=2, help="Alpha-Beta search depth.")
    parser.add_argument("--epsilon", type=float, default=0.15, help="Exploration rate.")
    parser.add_argument("--max-plies", type=int, default=140, help="Max plies per game.")
    parser.add_argument("--blend-alpha", type=float, default=0.7, help="Outcome vs search blend.")
    parser.add_argument("--score-scale", type=float, default=25.0, help="tanh scaling factor.")
    parser.add_argument("--output-scale", type=float, default=10.0, help="Exported eval scale.")
    parser.add_argument("--time-limit-ms", type=float, default=100.0, help="Per-move time limit.")
    parser.add_argument("--seed", type=int, default=42, help="RNG seed.")
    parser.add_argument(
        "--bootstrap-from",
        type=Path,
        default=None,
        help="Optional existing JSON model to use instead of HeuristicEval.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("models/ridge_v1.json"),
        help="Output JSON weights path.",
    )
    args = parser.parse_args()

    t0 = time.perf_counter()
    teacher: Evaluator = (
        JsonLinearEval.from_json(args.bootstrap_from)
        if args.bootstrap_from is not None
        else HeuristicEval()
    )
    print(
        f"Generating {args.games} self-play games "
        f"(span={args.span}, ncaps={args.ncaps}, depth={args.depth}, eps={args.epsilon})..."
    )
    games = generate_self_play_data(
        num_games=args.games,
        span=args.span,
        ncaps=args.ncaps,
        depth=args.depth,
        epsilon=args.epsilon,
        max_plies=args.max_plies,
        seed=args.seed,
        evaluator=teacher,
        time_limit_ms=args.time_limit_ms,
    )
    wins_o = sum(1 for g in games if g.winner == Player.ORANGE)
    wins_r = sum(1 for g in games if g.winner == Player.ROSE)
    draws = sum(1 for g in games if g.winner is None)
    gen_sec = time.perf_counter() - t0
    print(f"Generated in {gen_sec:.1f}s (O={wins_o}, R={wins_r}, D={draws})")

    model = train_ridge_model(
        games,
        blend_alpha=args.blend_alpha,
        score_scale=args.score_scale,
        output_scale=args.output_scale,
        seed=args.seed,
        extra_metadata={
            "span": args.span,
            "ncaps": args.ncaps,
            "depth": args.depth,
            "epsilon": args.epsilon,
            "teacher": str(args.bootstrap_from) if args.bootstrap_from else "HeuristicEval",
            "wins_orange": wins_o,
            "wins_rose": wins_r,
            "draws": draws,
            "gen_seconds": round(gen_sec, 2),
        },
    )

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(model, indent=2) + "\n", encoding="utf-8")

    meta = model["metadata"]
    assert isinstance(meta, dict)
    print(
        f"Saved {args.out} | best alpha={meta['alpha']} | "
        f"val_mse={meta['val_mse']} | val_sign_acc={meta['val_sign_acc']}"
    )
    print("Weights:")
    for name, weight in zip(model["feature_names"], model["weights"], strict=True):
        print(f"  {name:<22s}: {weight:+.4f}")


if __name__ == "__main__":
    main()
