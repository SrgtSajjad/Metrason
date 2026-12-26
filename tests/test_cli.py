"""Tests for the interactive Metrason CLI demo (HvH, HvAI, AIvAI)."""

from __future__ import annotations

from metrason import Action, GameConfig
from metrason.cli import (
    AGENT_CHOICES,
    build_agent,
    main,
    parse_human_action,
    run_cli_game,
)


def test_parse_human_action_formats() -> None:
    legal = [
        Action.place_brick(0, 0),
        Action.place_brick(0, 2),
        Action.place_brick_with_cap(1, 0),
        Action.retrieve_cap(2),
    ]
    assert parse_human_action("0", legal) == legal[0]
    assert parse_human_action("2", legal) == legal[2]
    assert parse_human_action("0 2", legal) == legal[1]
    assert parse_human_action("b 0 0", legal) == legal[0]
    assert parse_human_action("c 1 0", legal) == legal[2]
    assert parse_human_action("cap 1 0", legal) == legal[2]
    assert parse_human_action("ret 2", legal) == legal[3]
    assert parse_human_action("r 2", legal) == legal[3]
    assert parse_human_action("99", legal) is None
    assert parse_human_action("0 4", legal) is None
    assert parse_human_action("nonsense", legal) is None


def test_build_agent_supports_all_choices() -> None:
    for spec in AGENT_CHOICES:
        agent = build_agent(spec, depth=2, time_limit_ms=50.0, seed=1)
        assert agent.name


def test_cli_aivai_runs_to_completion(capsys) -> None:
    rc = main(
        [
            "--mode",
            "aivai",
            "--span",
            "5",
            "--ncaps",
            "2",
            "--orange",
            "ab-ridge",
            "--rose",
            "random",
            "--depth",
            "2",
            "--time-limit-ms",
            "50",
            "--seed",
            "3",
        ]
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert "Metrason CLI (AIVAI)" in out
    assert "Result:" in out


def test_cli_hvai_scripted_input_and_quit() -> None:
    inputs = iter(["0", "help", "quit"])
    outputs: list[str] = []
    rc = run_cli_game(
        mode="hvai",
        config=GameConfig(span=5, ncaps=2),
        orange_spec="random",
        rose_spec="greedy-heuristic",
        human_color="orange",
        depth=1,
        time_limit_ms=50.0,
        seed=5,
        max_plies=20,
        delay_sec=0.0,
        model_path=None,
        input_fn=lambda _prompt: next(inputs),
        out_fn=outputs.append,
    )
    assert rc == 0
    joined = "\n".join(outputs)
    assert "ORANGE (Human)" in joined
    assert "ROSE (Greedy(Heuristic))" in joined
    assert "Game aborted by user." in joined
