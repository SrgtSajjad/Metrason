"""Tests for simulation Env, deterministic replay, and ASCII rendering."""

from __future__ import annotations

import ast
import random
from pathlib import Path

import pytest

from metrason import Action, Env, Game, GameConfig, GameStatus, Player


def _make_seeded_random_policy(seed: int):
    rng = random.Random(seed)

    def policy(game: Game, state):
        return rng.choice(game.legal_actions(state))

    return policy


def test_env_requires_reset_before_use() -> None:
    env = Env()
    with pytest.raises(RuntimeError):
        env.legal_actions()
    with pytest.raises(RuntimeError):
        env.step(Action.place_brick(0, 0))
    with pytest.raises(RuntimeError):
        env.render_ascii()


def test_env_reset_step_and_terminal_reward() -> None:
    cfg = GameConfig(span=5, ncaps=2, cap_spawn="fixed", fixed_caps=((0, 0), (0, 4)))
    env = Env(cfg)
    s0 = env.reset(seed=7)
    assert s0.ply == 0
    assert s0.turn == Player.ORANGE
    assert len(env.legal_actions()) == 5

    r1 = env.step(Action.place_brick(0, 0))  # O captures cap 0
    assert not r1.done
    assert r1.reward == 0.0
    assert r1.actor == Player.ORANGE
    assert r1.info["ply"] == 1

    r2 = env.step(Action.place_brick(0, 2))  # R
    assert not r2.done
    assert r2.reward == 0.0

    r3 = env.step(Action.place_brick(0, 4))  # O captures cap 1 -> instant win
    assert r3.done
    assert r3.status == GameStatus.WIN_ORANGE
    assert r3.end_reason == "all_caps"
    assert r3.reward == 1.0
    assert r3.info["legal_count"] == 0
    assert env.legal_actions() == []


def test_seeded_random_matches_replay_deterministically() -> None:
    for match_seed in range(25):
        cfg = GameConfig(span=7, ncaps=3, cap_spawn="classic_random")
        env1 = Env(cfg)
        rec1 = env1.play_match(
            _make_seeded_random_policy(100 + match_seed),
            _make_seeded_random_policy(200 + match_seed),
            seed=match_seed,
        )

        env2 = Env(cfg)
        rec2 = env2.play_match(
            _make_seeded_random_policy(100 + match_seed),
            _make_seeded_random_policy(200 + match_seed),
            seed=match_seed,
        )

        assert rec1.actions == rec2.actions
        assert rec1.status == rec2.status
        assert rec1.end_reason == rec2.end_reason
        assert rec1.winner == rec2.winner
        assert rec1.final_state.zobrist_hash == rec2.final_state.zobrist_hash
        assert rec1.final_state.bricks == rec2.final_state.bricks
        assert rec1.final_state.caps == rec2.final_state.caps
        assert len(rec1.move_times_ms) == rec1.plies

        # Replay reproduces exact final state.
        replayed = Env(cfg).replay(rec1.actions, seed=match_seed)
        assert replayed.zobrist_hash == rec1.final_state.zobrist_hash
        assert replayed.status == rec1.status
        assert replayed.end_reason == rec1.end_reason


def test_play_match_protects_env_state_from_policy_mutation() -> None:
    cfg = GameConfig(span=5, ncaps=2, cap_spawn="fixed", fixed_caps=((0, 0), (0, 4)))
    env = Env(cfg)

    def mutating_policy(game: Game, state):
        actions = game.legal_actions(state)
        state.bricks[(4, 0)] = Player.ROSE  # attempt unauthorized mutation
        return actions[0]

    rec = env.play_match(mutating_policy, mutating_policy, seed=0, max_plies=2)
    assert (4, 0) not in rec.final_state.bricks


def test_render_ascii_shows_bricks_caps_fringe_and_legal_hints() -> None:
    cfg = GameConfig(
        span=5,
        ncaps=3,
        cap_spawn="fixed",
        fixed_caps=((0, 0), (2, 1), (1, "right")),
    )
    env = Env(cfg)
    env.reset()
    env.step(Action.place_brick(0, 0))  # O captures cap 0
    env.step(Action.place_brick(0, 3))  # R

    board = env.render_ascii(show_legal=True)
    assert "Turn: ORANGE" in board
    assert "Caps Owned: O=1 R=0" in board
    assert "[O0]" in board  # Orange brick with cap 0
    assert "[R ]" in board  # Rose brick
    assert "[c1]" in board  # Free in-pyramid cap 1
    assert "f2" in board  # Free right-fringe cap 2
    assert "[+ ]" in board  # Legal move hint marker


def test_env_does_not_import_agents_or_evals() -> None:
    env_path = Path(__file__).resolve().parents[1] / "src" / "metrason" / "env.py"
    tree = ast.parse(env_path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            assert "agents" not in node.module
            assert "evals" not in node.module
        elif isinstance(node, ast.Import):
            for alias in node.names:
                assert "agents" not in alias.name
                assert "evals" not in alias.name
