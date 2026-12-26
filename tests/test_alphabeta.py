"""Tests for AlphaBetaAgent: correctness, pruning/TT/ordering ablations, time budget, strength."""

from __future__ import annotations

from metrason import Action, Env, Game, GameConfig, Player
from metrason.agents import AlphaBetaAgent, GreedyAgent
from metrason.evals import WIN_SCORE, HeuristicEval


def test_alphabeta_matches_plain_negamax_score_and_reduces_nodes() -> None:
    cfg = GameConfig(span=6, ncaps=3, cap_spawn="fixed", fixed_caps=((0, 1), (1, 2), (2, "left")))
    game = Game(cfg)
    state = game.new_state()
    ev = HeuristicEval()

    plain = AlphaBetaAgent(
        ev, max_depth=3, use_tt=False, use_ordering=False, use_alpha_beta=False
    )
    pruned = AlphaBetaAgent(
        ev, max_depth=3, use_tt=True, use_ordering=True, use_alpha_beta=True
    )

    _a_plain, s_plain = plain.select_action(game, state)
    _a_pruned, s_pruned = pruned.select_action(game, state)

    assert s_pruned.depth == 3
    assert s_plain.depth == 3
    assert abs(s_pruned.score - s_plain.score) < 1e-9
    assert s_pruned.nodes < s_plain.nodes
    assert s_pruned.cutoffs > 0


def test_alphabeta_tt_and_ordering_improve_efficiency() -> None:
    cfg = GameConfig(span=7, ncaps=3, cap_spawn="classic_random")
    game = Game(cfg)
    state = game.new_state(seed=11)
    ev = HeuristicEval()

    base = AlphaBetaAgent(ev, max_depth=3, use_tt=False, use_ordering=False)
    with_both = AlphaBetaAgent(ev, max_depth=3, use_tt=True, use_ordering=True)

    _a1, s_base = base.select_action(game, state)
    _a2, s_both = with_both.select_action(game, state)

    assert abs(s_base.score - s_both.score) < 1e-9
    assert s_both.nodes < s_base.nodes


def test_alphabeta_finds_forced_win_in_3_plies() -> None:
    # Orange owns 0 caps, Rose owns 0 caps; caps at (0,0) and (0,4).
    # Actually place cap 0 on (0,0) already for Orange, free caps at (0,4) and (0,2)?
    # Better: span=5, ncaps=2, caps at (0,0) and (0,4). Wait for immediate win on ply 3.
    game = Game(GameConfig(span=5, ncaps=2, cap_spawn="fixed", fixed_caps=((0, 0), (0, 4))))
    state = game.new_state()
    game.apply_move(state, Action.place_brick(0, 0))  # O cap 0
    game.apply_move(state, Action.place_brick(0, 2))  # R

    agent = AlphaBetaAgent(HeuristicEval(), max_depth=3)
    action, stats = agent.select_action(game, state)
    assert action == Action.place_brick(0, 4)
    assert stats.score == WIN_SCORE - 3
    assert stats.depth == 1  # stops early once forced win is proven


def test_alphabeta_respects_time_limit_and_leaves_state_intact() -> None:
    cfg = GameConfig(span=15, ncaps=3, cap_spawn="classic_random")
    game = Game(cfg)
    state = game.new_state(seed=7)
    before = state.copy()

    agent = AlphaBetaAgent(
        HeuristicEval(),
        max_depth=6,
        time_limit_ms=40.0,
        time_check_interval=64,
    )
    action, stats = agent.select_action(game, state)

    assert action in game.legal_actions(state)
    assert stats.extra["timed_out"] is True
    assert stats.depth < 6
    assert stats.elapsed_ms < 250.0
    # Caller's state must remain untouched even after timeout unwind.
    assert state.zobrist_hash == before.zobrist_hash
    assert state.bricks == before.bricks
    assert state.caps == before.caps
    assert state.turn == before.turn


def test_alphabeta_consistently_beats_greedy() -> None:
    cfg = GameConfig(span=7, ncaps=3, cap_spawn="classic_random")
    ev = HeuristicEval()
    ab_wins = 0
    greedy_wins = 0
    draws = 0

    for pair_seed in range(10):
        # Game A: AB = ORANGE, Greedy = ROSE
        ab_a = AlphaBetaAgent(ev, max_depth=3, time_limit_ms=200.0)
        gr_a = GreedyAgent(ev, seed=100 + pair_seed)
        rec_a = Env(cfg).play_match(ab_a, gr_a, seed=pair_seed, max_plies=150)
        if rec_a.winner == Player.ORANGE:
            ab_wins += 1
        elif rec_a.winner == Player.ROSE:
            greedy_wins += 1
        else:
            draws += 1

        # Game B: Greedy = ORANGE, AB = ROSE
        ab_b = AlphaBetaAgent(ev, max_depth=3, time_limit_ms=200.0)
        gr_b = GreedyAgent(ev, seed=200 + pair_seed)
        rec_b = Env(cfg).play_match(gr_b, ab_b, seed=pair_seed, max_plies=150)
        if rec_b.winner == Player.ROSE:
            ab_wins += 1
        elif rec_b.winner == Player.ORANGE:
            greedy_wins += 1
        else:
            draws += 1

    assert ab_wins + greedy_wins + draws == 20
    assert ab_wins > greedy_wins, f"Expected AB > Greedy, got {ab_wins}W-{greedy_wins}L-{draws}D"
