"""Tests for Agent base, RandomAgent, GreedyAgent, shared features, and HeuristicEval."""

from __future__ import annotations

import ast
import math
import random
from pathlib import Path

from metrason import Action, Env, Game, GameConfig, GameStatus, Player
from metrason.agents import GreedyAgent, RandomAgent
from metrason.evals import (
    FEATURE_NAMES,
    WIN_SCORE,
    HeuristicEval,
    extract_features,
)


def test_feature_vector_length_and_anti_symmetry() -> None:
    assert len(FEATURE_NAMES) == 12
    rng = random.Random(42)

    for g_idx in range(20):
        game = Game(GameConfig(span=7, ncaps=3, cap_spawn="classic_random"))
        state = game.new_state(seed=g_idx)
        for _ in range(rng.randint(0, 14)):
            actions = game.legal_actions(state)
            if not actions:
                break
            game.apply_move(state, rng.choice(actions))

        f0 = extract_features(game, state, Player.ORANGE)
        f1 = extract_features(game, state, Player.ROSE)
        assert len(f0) == 12
        assert len(f1) == 12
        for a, b in zip(f0, f1, strict=True):
            assert math.isclose(a, -b, abs_tol=1e-12)


def test_heuristic_terminal_scores_prefer_faster_wins() -> None:
    game = Game(GameConfig(span=5, ncaps=2, cap_spawn="fixed", fixed_caps=((0, 0), (0, 4))))
    ev = HeuristicEval()

    s_fast = game.new_state()
    game.apply_move(s_fast, Action.place_brick(0, 0))  # O cap 0
    game.apply_move(s_fast, Action.place_brick(0, 2))  # R
    game.apply_move(s_fast, Action.place_brick(0, 4))  # O cap 1 -> win ply 3
    assert s_fast.status == GameStatus.WIN_ORANGE
    assert ev.evaluate(game, s_fast, Player.ORANGE) == WIN_SCORE - 3
    assert ev.evaluate(game, s_fast, Player.ROSE) == -(WIN_SCORE - 3)

    s_slow = s_fast.copy()
    s_slow.ply = 10
    assert ev.evaluate(game, s_fast, Player.ORANGE) > ev.evaluate(game, s_slow, Player.ORANGE)


def test_greedy_takes_immediate_winning_cap_capture() -> None:
    game = Game(GameConfig(span=5, ncaps=2, cap_spawn="fixed", fixed_caps=((0, 0), (0, 4))))
    state = game.new_state()
    game.apply_move(state, Action.place_brick(0, 0))  # O captures cap 0
    game.apply_move(state, Action.place_brick(0, 2))  # R

    agent = GreedyAgent(HeuristicEval())
    action, stats = agent.select_action(game, state)
    assert action == Action.place_brick(0, 4)
    assert stats.depth == 1
    assert stats.score == WIN_SCORE - 3


def test_greedy_heuristic_decisively_beats_random_over_100_color_swapped_games() -> None:
    cfg = GameConfig(span=9, ncaps=3, cap_spawn="classic_random")
    ev = HeuristicEval()
    greedy_wins = 0
    random_wins = 0
    draws = 0

    for pair_seed in range(50):
        # Game A: Greedy = ORANGE, Random = ROSE
        g_agent = GreedyAgent(ev, seed=1000 + pair_seed)
        r_agent = RandomAgent(seed=2000 + pair_seed)
        rec_a = Env(cfg).play_match(g_agent, r_agent, seed=pair_seed, max_plies=200)
        if rec_a.winner == Player.ORANGE:
            greedy_wins += 1
        elif rec_a.winner == Player.ROSE:
            random_wins += 1
        else:
            draws += 1

        # Game B: Random = ORANGE, Greedy = ROSE (same cap spawn!)
        g_agent_b = GreedyAgent(ev, seed=3000 + pair_seed)
        r_agent_b = RandomAgent(seed=4000 + pair_seed)
        rec_b = Env(cfg).play_match(r_agent_b, g_agent_b, seed=pair_seed, max_plies=200)
        if rec_b.winner == Player.ROSE:
            greedy_wins += 1
        elif rec_b.winner == Player.ORANGE:
            random_wins += 1
        else:
            draws += 1

    assert greedy_wins + random_wins + draws == 100
    assert greedy_wins >= 85, f"Expected >=85 wins, got {greedy_wins}W-{random_wins}L-{draws}D"


def test_agents_and_evals_never_import_env() -> None:
    src_root = Path(__file__).resolve().parents[1] / "src" / "metrason"
    for folder in ("agents", "evals"):
        for py_file in (src_root / folder).glob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module:
                    assert not node.module.endswith(".env") and node.module != "metrason.env"
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        assert alias.name != "metrason.env"
