"""Tests for JsonLinearEval, exported models/ridge_v1.json, and offline Ridge trainer."""

from __future__ import annotations

import ast
import importlib.util
import json
import math
import random
from pathlib import Path

import pytest

from metrason import Env, Game, GameConfig, Player
from metrason.agents import GreedyAgent, RandomAgent
from metrason.evals import FEATURE_NAMES, WIN_SCORE, JsonLinearEval

REPO_ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = REPO_ROOT / "models" / "ridge_v1.json"


def test_linear_json_uses_only_stdlib_and_no_env() -> None:
    path = REPO_ROOT / "src" / "metrason" / "evals" / "linear_json.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    forbidden = {"numpy", "sklearn", "scipy", "pandas", "torch"}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            root = node.module.split(".")[0]
            assert root not in forbidden
            assert not node.module.endswith(".env") and node.module != "metrason.env"
        elif isinstance(node, ast.Import):
            for alias in node.names:
                assert alias.name.split(".")[0] not in forbidden
                assert alias.name != "metrason.env"


def test_linear_json_reorders_features_and_preserves_anti_symmetry() -> None:
    reversed_names = list(reversed(FEATURE_NAMES))
    weights = [float(i + 1) for i in range(len(FEATURE_NAMES))]
    ev = JsonLinearEval.from_dict(
        {
            "feature_names": reversed_names,
            "weights": weights,
            "bias": 0.0,
            "scale": 10.0,
        }
    )
    assert ev.weights == tuple(reversed(weights))

    rng = random.Random(99)
    game = Game(GameConfig(span=7, ncaps=3))
    state = game.new_state(seed=7)
    for _ in range(8):
        acts = game.legal_actions(state)
        if not acts:
            break
        game.apply_move(state, rng.choice(acts))

    s0 = ev.evaluate(game, state, Player.ORANGE)
    s1 = ev.evaluate(game, state, Player.ROSE)
    assert math.isclose(s0, -s1, abs_tol=1e-12)


def test_exported_ridge_v1_model_schema_and_strength() -> None:
    assert MODEL_PATH.exists(), f"Missing exported model at {MODEL_PATH}"
    data = json.loads(MODEL_PATH.read_text(encoding="utf-8"))
    assert data["version"] == 1
    assert data["model"] == "ridge_linear"
    assert tuple(data["feature_names"]) == FEATURE_NAMES
    assert len(data["weights"]) == len(FEATURE_NAMES)
    assert all(math.isfinite(w) for w in data["weights"])
    assert data["metadata"]["train_games"] > 0
    assert data["metadata"]["val_games"] > 0

    ev = JsonLinearEval.from_json(MODEL_PATH)
    # Terminal scoring must still override linear dot product.
    game = Game(GameConfig(span=5, ncaps=2, cap_spawn="fixed", fixed_caps=((0, 0), (0, 4))))
    st = game.new_state()
    from metrason import Action

    game.apply_move(st, Action.place_brick(0, 0))
    game.apply_move(st, Action.place_brick(0, 2))
    game.apply_move(st, Action.place_brick(0, 4))
    assert ev.evaluate(game, st, Player.ORANGE) == WIN_SCORE - 3

    # Greedy(ridge_v1) should decisively beat Random over 40 color-swapped games.
    cfg = GameConfig(span=9, ncaps=3, cap_spawn="classic_random")
    wins = 0
    losses = 0
    for seed in range(20):
        ra = Env(cfg).play_match(
            GreedyAgent(ev, seed=10 + seed), RandomAgent(seed=100 + seed), seed=seed, max_plies=180
        )
        rb = Env(cfg).play_match(
            RandomAgent(seed=200 + seed), GreedyAgent(ev, seed=20 + seed), seed=seed, max_plies=180
        )
        wins += (ra.winner == Player.ORANGE) + (rb.winner == Player.ROSE)
        losses += (ra.winner == Player.ROSE) + (rb.winner == Player.ORANGE)
    assert wins >= 30 and wins > losses, f"Expected strong Ridge play, got {wins}W-{losses}L"


def test_train_eval_pipeline_small_run() -> None:
    pytest.importorskip("numpy")
    spec = importlib.util.spec_from_file_location(
        "train_eval", REPO_ROOT / "scripts" / "train_eval.py"
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    import sys

    sys.modules["train_eval"] = mod
    spec.loader.exec_module(mod)

    games = mod.generate_self_play_data(
        num_games=6, span=5, ncaps=2, depth=1, epsilon=0.25, max_plies=40, seed=1, time_limit_ms=50
    )
    assert len(games) == 6
    model = mod.train_ridge_model(games, alphas=(0.1, 1.0, 10.0), seed=1)
    assert model["model"] == "ridge_linear"
    assert len(model["weights"]) == len(FEATURE_NAMES)
    assert model["metadata"]["train_games"] + model["metadata"]["val_games"] == 6
    assert model["metadata"]["fit_intercept"] is False
