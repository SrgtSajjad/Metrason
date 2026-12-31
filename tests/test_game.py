"""Comprehensive unit test matrix for Metrason core Game rules (docs/03-game-rules-spec.md)."""

from __future__ import annotations

import random

import pytest

from metrason import (
    Action,
    ActionType,
    Cap,
    CapLocation,
    Game,
    GameConfig,
    GameStatus,
    Player,
)
from metrason.rules import register_end_condition, register_move_filter, register_winner_rule


# --- 1. Initial state geometry ---
def test_initial_state_geometry_default_span_15() -> None:
    game = Game()
    assert game.config.span == 15
    assert game.config.ncaps == 3
    assert game.config.winner_rule == "caps_tiebreak"
    assert game.config.move_filters == ("no_cap_on_ground",)

    state = game.new_state(seed=42)
    assert len(state.height) == 30
    assert len(state.bond) == 30
    assert len(state.blocked) == 30
    assert all(h == 0 for h in state.height)
    assert all(b == 0 for b in state.blocked)
    for k in range(15):
        assert state.bond[2 * k] == 2 * k + 1
        assert state.bond[2 * k + 1] == 2 * k
    assert len(state.caps) == 3
    assert state.max_row == -1
    assert state.status == GameStatus.ONGOING

    actions = game.legal_actions(state)
    assert len(actions) == 15
    assert all(a.action_type == ActionType.PLACE_BRICK and a.row == 0 for a in actions)
    assert {a.col for a in actions} == set(range(15))


# --- 2. Pyramid stacking & bond updates up to apex ---
def test_pyramid_stacking_to_apex() -> None:
    span = 4
    game = Game(GameConfig(span=span, ncaps=0))
    state = game.new_state(seed=1)

    for row in range(span):
        for col in range(span - row):
            act = Action.place_brick(row, col)
            assert act in game.legal_actions(state)
            game.apply_move(state, act)

    assert len(state.bricks) == span * (span + 1) // 2
    assert state.max_row == span - 1
    assert (span - 1, 0) in state.bricks
    assert state.status != GameStatus.ONGOING
    assert state.end_reason == "stalemate_win"
    assert game.legal_actions(state) == []


# --- 3. Cap blocking prevents left, right, and upper-supported placements ---
def test_cap_blocking_prevents_neighbors_and_upper_bricks() -> None:
    game = Game(
        GameConfig(
            span=5,
            ncaps=2,
            cap_spawn="fixed",
            fixed_caps=((0, 2), (4, 0)),
        )
    )
    state = game.new_state()

    # Orange builds base bricks around col 2 so upper slots would otherwise be legal.
    game.apply_move(state, Action.place_brick(0, 1))  # O
    game.apply_move(state, Action.place_brick(0, 3))  # R
    # Place at (0, 2) -> Orange captures cap 0 at (0, 2).
    game.apply_move(state, Action.place_brick(0, 2))  # O captures cap 0

    cap0 = state.caps[0]
    assert cap0.owner == Player.ORANGE
    assert cap0.location == CapLocation.ON_WALL
    # Slot j=4,5 -> blocked slots 3,4,5,6.
    assert state.blocked == [0, 0, 0, 1, 1, 1, 1, 0, 0, 0]

    legal = set(game.legal_actions(state))
    # Upper-supported bricks (1, 1) [slots 3,4] and (1, 2) [slots 5,6] must be blocked.
    assert Action.place_brick(1, 1) not in legal
    assert Action.place_brick(1, 2) not in legal
    # Adjacent ground bricks (0, 0) [slots 0,1] and (0, 4) [slots 8,9] remain legal.
    assert Action.place_brick(0, 0) in legal
    assert Action.place_brick(0, 4) in legal

    # Also verify left/right ground neighbor blocking directly.
    game2 = Game(
        GameConfig(span=5, ncaps=2, cap_spawn="fixed", fixed_caps=((0, 2), (4, 0)))
    )
    s2 = game2.new_state()
    game2.apply_move(s2, Action.place_brick(0, 2))
    legal2 = set(game2.legal_actions(s2))
    assert Action.place_brick(0, 1) not in legal2
    assert Action.place_brick(0, 3) not in legal2
    assert Action.place_brick(0, 0) in legal2
    assert Action.place_brick(0, 4) in legal2


# --- 4. Overlapping caps reference counting ---
def test_overlapping_caps_reference_counting() -> None:
    game = Game(
        GameConfig(
            span=5,
            ncaps=3,
            cap_spawn="fixed",
            fixed_caps=((0, 0), (1, 1), (4, 0)),
        )
    )
    state = game.new_state()

    # Build base (0,1), (0,2), then capture (0,0) [slots 0,1 -> blocks 0,1,2] and
    # (1,1) [slots 3,4 -> blocks 2,3,4,5]. Shared slot 2 has blocked[2] == 2!
    game.apply_move(state, Action.place_brick(0, 1))  # O
    game.apply_move(state, Action.place_brick(0, 2))  # R
    game.apply_move(state, Action.place_brick(0, 0))  # O captures cap 0 -> blocks [0,1,2]
    assert state.blocked[2] == 1

    game.apply_move(state, Action.place_brick(1, 1))  # R captures cap 1 -> blocks [2,3,4,5]
    assert state.blocked[2] == 2
    assert state.blocked[0] == 1
    assert state.blocked[5] == 1

    # Orange retrieves cap 0 -> slot 2 MUST remain blocked (ref count 1).
    game.apply_move(state, Action.retrieve_cap(0))
    assert state.blocked[2] == 1
    assert state.blocked[0] == 0
    assert state.blocked[1] == 0
    assert state.blocked[3] == 1
    # (1, 0) occupies slots (1, 2), so still blocked by cap 1!
    assert Action.place_brick(1, 0) not in game.legal_actions(state)

    # Rose retrieves cap 1 -> slot 2 finally drops to 0 and (1, 0) becomes legal!
    game.apply_move(state, Action.retrieve_cap(1))
    assert all(b == 0 for b in state.blocked)
    assert Action.place_brick(1, 0) in game.legal_actions(state)


# --- 5. In-pyramid cap capture vs fringe cap capture ---
def test_in_pyramid_and_fringe_cap_capture() -> None:
    game = Game(
        GameConfig(
            span=5,
            ncaps=3,
            cap_spawn="fixed",
            fixed_caps=((0, 2), (0, "left"), (4, 0)),
        )
    )
    state = game.new_state()

    # Exact hit captures in-pyramid cap 0 (NOT fringe cap 1).
    game.apply_move(state, Action.place_brick(0, 2))
    assert state.caps[0].owner == Player.ORANGE
    assert state.caps[0].location == CapLocation.ON_WALL
    assert state.caps[1].owner == -1
    assert state.caps[1].location == CapLocation.FREE_FRINGE

    # Any brick on row 0 captures fringe cap 1.
    game.apply_move(state, Action.place_brick(0, 4))
    assert state.caps[1].owner == Player.ROSE
    assert state.caps[1].location == CapLocation.ON_WALL
    assert (state.caps[1].row, state.caps[1].col) == (0, 4)


# --- 6. PDF §5.3 priority ---
def test_capture_priority_in_pyramid_beats_fringe_same_row() -> None:
    game = Game(
        GameConfig(
            span=5,
            ncaps=3,
            cap_spawn="fixed",
            fixed_caps=((0, "right"), (0, 1), (4, 0)),  # fringe has smaller cap_id!
        )
    )
    state = game.new_state()
    game.apply_move(state, Action.place_brick(0, 1))

    # Even though fringe cap 0 has a smaller cap_id, in-pyramid cap 1 MUST win.
    assert state.caps[1].owner == Player.ORANGE
    assert state.caps[1].location == CapLocation.ON_WALL
    assert state.caps[0].owner == -1
    assert state.caps[0].location == CapLocation.FREE_FRINGE


# --- 7. PLACE_BRICK_WITH_CAP forbidden on free cap or fringe row ---
def test_place_brick_with_cap_forbidden_on_free_cap_or_fringe_row() -> None:
    game = Game(
        GameConfig(
            span=5,
            ncaps=3,
            cap_spawn="fixed",
            fixed_caps=((0, 2), (1, "left"), (2, 0)),
            move_filters=(),
        )
    )
    state = game.new_state()
    # Give Orange cap 0 in reserve via state setup.
    state = game.state_from_caps(
        [
            Cap(0, owner=Player.ORANGE, location=CapLocation.IN_RESERVE),
            Cap(1, owner=-1, location=CapLocation.FREE_IN_PYRAMID, row=0, col=2),
            Cap(2, owner=-1, location=CapLocation.FREE_FRINGE, row=1, side="left"),
        ],
        turn=Player.ORANGE,
    )
    game.apply_move(state, Action.place_brick(0, 0))  # O
    game.apply_move(state, Action.place_brick(0, 1))  # R
    # Now Orange's turn: row 1 slot (1, 0) is legal for plain brick, but row 1 has a fringe cap!
    legal = set(game.legal_actions(state))
    assert Action.place_brick(0, 2) in legal
    assert Action.place_brick_with_cap(0, 2) not in legal  # free in-pyramid cap
    assert Action.place_brick(1, 0) in legal
    assert Action.place_brick_with_cap(1, 0) not in legal  # free fringe cap on row 1
    assert Action.place_brick_with_cap(0, 4) in legal  # clear slot allowed

    # Direct apply_move must raise ValueError without mutating state.
    snapshot = state.copy()
    with pytest.raises(ValueError):
        game.apply_move(state, Action.place_brick_with_cap(0, 2))
    assert state.bricks == snapshot.bricks
    assert state.reserve == snapshot.reserve
    assert state.zobrist_hash == snapshot.zobrist_hash


# --- 8. Immediate win upon owning all ncaps caps ---
def test_immediate_win_all_caps() -> None:
    game = Game(
        GameConfig(
            span=5,
            ncaps=2,
            cap_spawn="fixed",
            fixed_caps=((0, 0), (0, 4)),
        )
    )
    state = game.new_state()
    game.apply_move(state, Action.place_brick(0, 0))  # O cap 0
    assert state.status == GameStatus.ONGOING
    game.apply_move(state, Action.place_brick(0, 2))  # R
    game.apply_move(state, Action.place_brick(0, 4))  # O cap 1 -> instant win!
    assert state.status == GameStatus.WIN_ORANGE
    assert state.end_reason == "all_caps"
    assert game.legal_actions(state) == []


# --- 9. Stalemate rules (PDF §8–§9) ---
def test_stalemate_leader_wins_immediately() -> None:
    # Span 3: Orange builds (0,0), (0,1), then (1,0) so max_row=1 is pure Orange.
    # Block remaining ground slot (0,2) with Orange's cap on (0,1) -> Rose has no brick move,
    # Wait: make it ORANGE's turn with no brick move while leading max_row=1.
    game = Game(GameConfig(span=2, ncaps=2))
    # Bricks: (0,0)=O, (0,1)=O, cap ON_WALL for Rose at (0,0) -> blocks ALL slots!
    state = game.state_from_caps(
        [
            Cap(0, owner=Player.ROSE, location=CapLocation.ON_WALL, row=0, col=0),
            Cap(1, owner=Player.ROSE, location=CapLocation.IN_RESERVE),
        ],
        turn=Player.ORANGE,
    )
    # Wait: Rose owns all caps in that setup; give cap 1 to Orange? No, give cap 1 free at (1,0).
    state = game.state_from_caps(
        [
            Cap(0, owner=Player.ROSE, location=CapLocation.ON_WALL, row=0, col=0),
            Cap(1, owner=-1, location=CapLocation.FREE_IN_PYRAMID, row=1, col=0),
        ],
        turn=Player.ORANGE,
    )
    state.bricks[(0, 0)] = Player.ORANGE
    state.row_counts[0][Player.ORANGE] = 1
    state.max_row = 0
    state.height = [1, 1, 0, 0]
    state.bond = [-1, 2, 1, 3]
    state.zobrist_hash = game.compute_hash(state)
    state.history_hashes = {state.zobrist_hash: 1}
    # Orange has no brick move (cap 0 at (0,0) blocks 0,1,2 -> slot (0,1) at 2,3 is blocked),
    # and Orange exclusively leads max_row=0 -> Orange wins immediately!
    game.evaluate_terminal(state)
    assert state.status == GameStatus.WIN_ORANGE
    assert state.end_reason == "stalemate_win"


def test_stalemate_non_leader_with_cap_continues_without_cap_loses_or_draws() -> None:
    game = Game(GameConfig(span=2, ncaps=2, winner_rule="standard"))
    # Non-leader (ROSE) has NO brick moves, HAS a placed cap -> game stays ONGOING, only retrieve.
    state = game.state_from_caps(
        [
            Cap(0, owner=Player.ROSE, location=CapLocation.ON_WALL, row=0, col=0),
            Cap(1, owner=-1, location=CapLocation.FREE_IN_PYRAMID, row=1, col=0),
        ],
        turn=Player.ROSE,
    )
    state.bricks[(0, 0)] = Player.ORANGE
    state.row_counts[0][Player.ORANGE] = 1
    state.max_row = 0
    state.height = [1, 1, 0, 0]
    state.bond = [-1, 2, 1, 3]
    state.zobrist_hash = game.compute_hash(state)
    state.history_hashes = {state.zobrist_hash: 1}

    game.evaluate_terminal(state)
    assert state.status == GameStatus.ONGOING
    assert game.legal_actions(state) == [Action.retrieve_cap(0)]

    # Non-leader (ORANGE) has NO brick moves AND NO placed cap -> loses immediately!
    s_lose = game.state_from_caps(
        [
            Cap(0, owner=Player.ROSE, location=CapLocation.ON_WALL, row=0, col=0),
            Cap(1, owner=-1, location=CapLocation.FREE_IN_PYRAMID, row=1, col=0),
        ],
        turn=Player.ORANGE,
    )
    s_lose.bricks[(0, 0)] = Player.ROSE
    s_lose.row_counts[0][Player.ROSE] = 1
    s_lose.max_row = 0
    s_lose.height = [1, 1, 0, 0]
    s_lose.bond = [-1, 2, 1, 3]
    s_lose.zobrist_hash = game.compute_hash(s_lose)
    s_lose.history_hashes = {s_lose.zobrist_hash: 1}

    game.evaluate_terminal(s_lose)
    assert s_lose.status == GameStatus.WIN_ROSE
    assert s_lose.end_reason == "stalemate_win"

    # Tied max row with no brick moves and no retrievable cap -> DRAW!
    s_draw = game.state_from_caps(
        [
            Cap(0, owner=Player.ROSE, location=CapLocation.ON_WALL, row=0, col=0),
            Cap(1, owner=-1, location=CapLocation.FREE_IN_PYRAMID, row=1, col=0),
        ],
        turn=Player.ORANGE,
    )
    s_draw.bricks[(0, 0)] = Player.ORANGE
    s_draw.bricks[(0, 1)] = Player.ROSE
    s_draw.row_counts[0] = [1, 1]
    s_draw.max_row = 0
    s_draw.height = [1, 1, 1, 1]
    s_draw.bond = [-1, 2, 1, 4]
    s_draw.zobrist_hash = game.compute_hash(s_draw)
    s_draw.history_hashes = {s_draw.zobrist_hash: 1}

    game.evaluate_terminal(s_draw)
    assert s_draw.status == GameStatus.DRAW
    assert s_draw.end_reason == "stalemate_draw"


# --- 10. apply_move + undo_move exact restoration over 200+ random games ---
def test_apply_and_undo_exact_restoration_over_250_random_games() -> None:
    rng = random.Random(2026)
    for g_idx in range(250):
        span = rng.choice([3, 4, 5, 7])
        ncaps = rng.choice([0, 2, 3])
        spawn = "classic_random" if g_idx % 2 == 0 else "symmetric_mirror"
        game = Game(GameConfig(span=span, ncaps=ncaps, cap_spawn=spawn))
        state = game.new_state(seed=g_idx)

        history: list[tuple] = []
        for _ in range(120):
            actions = game.legal_actions(state)
            if not actions:
                break
            act = rng.choice(actions)
            snapshot = state.copy()
            tok = game.apply_move(state, act)
            # Hash must stay consistent after every forward move.
            assert state.zobrist_hash == game.compute_hash(state)
            history.append((snapshot, tok))

        # Unwind entire game and verify exact restoration at every single ply.
        for snapshot, tok in reversed(history):
            game.undo_move(state, tok)
            assert state.height == snapshot.height
            assert state.bond == snapshot.bond
            assert state.blocked == snapshot.blocked
            assert state.bricks == snapshot.bricks
            assert state.row_counts == snapshot.row_counts
            assert state.max_row == snapshot.max_row
            assert state.caps == snapshot.caps
            assert state.reserve == snapshot.reserve
            assert state.turn == snapshot.turn
            assert state.ply == snapshot.ply
            assert state.consecutive_retrievals == snapshot.consecutive_retrievals
            assert state.zobrist_hash == snapshot.zobrist_hash
            assert state.history_hashes == snapshot.history_hashes
            assert state.status == snapshot.status
            assert state.end_reason == snapshot.end_reason


# --- 11. Zobrist hash consistency and transposition matches ---
def test_zobrist_transposition_matches() -> None:
    game = Game(GameConfig(span=6, ncaps=2, cap_spawn="fixed", fixed_caps=((5, 0), (4, 0))))

    # Sequence A: O(0,0), R(0,1), O(0,2)
    s1 = game.new_state()
    for act in [Action.place_brick(0, 0), Action.place_brick(0, 1), Action.place_brick(0, 2)]:
        game.apply_move(s1, act)

    # Sequence B: O(0,2), R(0,1), O(0,0) -> identical board & turn!
    s2 = game.new_state()
    for act in [Action.place_brick(0, 2), Action.place_brick(0, 1), Action.place_brick(0, 0)]:
        game.apply_move(s2, act)

    assert s1.zobrist_hash == s2.zobrist_hash
    assert s1.zobrist_hash == game.compute_hash(s1)

    # Different owner distribution must produce a different hash.
    s3 = game.new_state()
    for act in [Action.place_brick(0, 1), Action.place_brick(0, 0), Action.place_brick(0, 2)]:
        game.apply_move(s3, act)
    assert s3.zobrist_hash != s1.zobrist_hash


# --- Extra checks: loop guards & pluggable hooks ---
def test_consecutive_retrieval_loop_guard_draws() -> None:
    game = Game(
        GameConfig(
            span=5,
            ncaps=3,
            cap_spawn="fixed",
            fixed_caps=((0, 0), (0, 4), (4, 0)),
            max_consecutive_retrievals=2,
            allow_repetition_draw=False,
        )
    )
    state = game.new_state()
    game.apply_move(state, Action.place_brick(0, 0))  # O cap 0
    game.apply_move(state, Action.place_brick(0, 4))  # R cap 1
    game.apply_move(state, Action.retrieve_cap(0))  # consecutive=1
    assert state.status == GameStatus.ONGOING
    game.apply_move(state, Action.retrieve_cap(1))  # consecutive=2 -> DRAW
    assert state.status == GameStatus.DRAW
    assert state.end_reason == "repetition"


def test_pluggable_filters_winner_and_end_condition_hooks() -> None:
    # Filter: no_cap_on_ground
    g_filter = Game(GameConfig(span=4, ncaps=2, move_filters=("no_cap_on_ground",)))
    s = g_filter.state_from_caps(
        [
            Cap(0, owner=Player.ORANGE, location=CapLocation.IN_RESERVE),
            Cap(1, owner=-1, location=CapLocation.FREE_IN_PYRAMID, row=3, col=0),
        ]
    )
    assert Action.place_brick_with_cap(0, 0) not in g_filter.legal_actions(s)

    # Winner rule: caps_tiebreak
    g_tie = Game(GameConfig(span=2, ncaps=2, winner_rule="caps_tiebreak"))
    st = g_tie.state_from_caps(
        [
            Cap(0, owner=Player.ORANGE, location=CapLocation.ON_WALL, row=0, col=0),
            Cap(1, owner=-1, location=CapLocation.FREE_IN_PYRAMID, row=1, col=0),
        ],
        turn=Player.ROSE,
    )
    st.bricks[(0, 0)] = Player.ORANGE
    st.bricks[(0, 1)] = Player.ROSE
    st.row_counts[0] = [1, 1]
    st.max_row = 0
    st.height = [1, 1, 1, 1]
    st.bond = [-1, 2, 1, 4]
    g_tie.evaluate_terminal(st)
    assert st.status == GameStatus.WIN_ORANGE

    # Custom registered end condition, winner rule, and move filter
    register_move_filter("_test_forbid_col_0", lambda _s, a, _g: a.col != 0)
    register_end_condition(
        "_test_stop_after_1_ply",
        lambda s, _g: (GameStatus.DRAW, "test_stop") if s.ply >= 1 else None,
    )
    register_winner_rule("_test_always_rose", lambda _s, _g: Player.ROSE)

    g_custom = Game(
        GameConfig(
            span=4,
            ncaps=0,
            move_filters=("_test_forbid_col_0",),
            end_conditions=("_test_stop_after_1_ply",),
            winner_rule="_test_always_rose",
        )
    )
    sc = g_custom.new_state()
    assert g_custom.row_leader(sc) == Player.ROSE
    assert all(a.col != 0 for a in g_custom.legal_actions(sc))
    g_custom.apply_move(sc, Action.place_brick(0, 1))
    assert sc.status == GameStatus.DRAW
    assert sc.end_reason == "test_stop"


def test_symmetric_mirror_spawn_is_symmetric() -> None:
    game = Game(GameConfig(span=15, ncaps=3, cap_spawn="symmetric_mirror"))
    state = game.new_state(seed=99)
    assert len(state.caps) == 3
    center_cap = state.caps[0]
    assert center_cap.location == CapLocation.FREE_IN_PYRAMID
    assert center_cap.row is not None and center_cap.col is not None
    assert center_cap.col == (15 - center_cap.row - 1) // 2

    c1, c2 = state.caps[1], state.caps[2]
    assert c1.row == c2.row
    if c1.location == CapLocation.FREE_IN_PYRAMID:
        assert c2.location == CapLocation.FREE_IN_PYRAMID
        assert c1.col is not None and c2.col is not None and c1.row is not None
        assert c1.col + c2.col == (15 - c1.row - 1)
    else:
        assert c1.location == CapLocation.FREE_FRINGE
        assert c2.location == CapLocation.FREE_FRINGE
        assert {c1.side, c2.side} == {"left", "right"}


def test_threefold_repetition_draw() -> None:
    game = Game(
        GameConfig(
            span=5,
            ncaps=3,
            cap_spawn="fixed",
            fixed_caps=((0, 0), (0, 4), (4, 0)),
            max_consecutive_retrievals=None,
            allow_repetition_draw=True,
        )
    )
    state = game.new_state()
    game.apply_move(state, Action.place_brick(0, 0))  # O cap 0 on wall
    game.apply_move(state, Action.place_brick(0, 4))  # R cap 1 on wall
    # Simulate returning to the exact same position 3 times.
    h = state.zobrist_hash
    state.history_hashes[h] = 2
    game.evaluate_terminal(state)
    assert state.status == GameStatus.ONGOING
    state.history_hashes[h] = 3
    game.evaluate_terminal(state)
    assert state.status == GameStatus.DRAW
    assert state.end_reason == "repetition"


def test_classic_random_spawn_is_deterministic_and_unique() -> None:
    game = Game(GameConfig(span=15, ncaps=3, cap_spawn="classic_random"))
    s1 = game.new_state(seed=12345)
    s2 = game.new_state(seed=12345)
    assert s1.caps == s2.caps

    keys: set[tuple] = set()
    for cap in s1.caps:
        if cap.location == CapLocation.FREE_IN_PYRAMID:
            assert cap.row is not None and cap.col is not None
            assert 0 <= cap.row < 15
            assert 0 <= cap.col < 15 - cap.row
            key = ("P", cap.row, cap.col)
        else:
            assert cap.location == CapLocation.FREE_FRINGE
            assert cap.row is not None and cap.side in ("left", "right")
            key = ("F", cap.row, cap.side)
        assert key not in keys
        keys.add(key)


def test_no_cap_on_ground_skips_row_0_spawns_and_reserve_placements() -> None:
    for strategy in ("classic_random", "symmetric_mirror"):
        game = Game(
            GameConfig(
                span=9,
                ncaps=3,
                cap_spawn=strategy,
                move_filters=("no_cap_on_ground",),
            )
        )
        for seed in range(50):
            state = game.new_state(seed=seed)
            assert all(cap.row is not None and cap.row >= 1 for cap in state.caps), (
                f"{strategy} seed={seed} spawned cap on row 0: {state.caps}"
            )

    # Reserve cap forbidden on row 0, allowed on row 1.
    g = Game(GameConfig(span=4, ncaps=2, move_filters=("no_cap_on_ground",)))
    s = g.state_from_caps(
        [
            Cap(0, owner=Player.ORANGE, location=CapLocation.IN_RESERVE),
            Cap(1, owner=-1, location=CapLocation.FREE_IN_PYRAMID, row=3, col=0),
        ]
    )
    g.apply_move(s, Action.place_brick(0, 0))  # O
    g.apply_move(s, Action.place_brick(0, 1))  # R
    legal = set(g.legal_actions(s))
    assert Action.place_brick_with_cap(0, 2) not in legal
    assert Action.place_brick_with_cap(0, 3) not in legal
    assert Action.place_brick_with_cap(1, 0) in legal
