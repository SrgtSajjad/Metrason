"""Tests for metrason.bridge JSON facade and scripts/build_pages.py packager."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

from metrason import bridge

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_bridge_new_game_apply_action_and_ai_move() -> None:
    opts = bridge.list_options()
    assert "ab-ridge" in opts["agents"]
    assert "classic_random" in opts["spawn_strategies"]

    s0 = bridge.new_game(
        config_dict={
            "span": 5,
            "ncaps": 2,
            "cap_spawn": "fixed",
            "fixed_caps": [[0, 0], [0, 4]],
        },
        seed=1,
        session_id="test_bridge",
    )
    assert s0["span"] == 5
    assert s0["turn"] == 0
    assert len(s0["legal_actions"]) == 5

    # Human move captures cap 0 at (0, 0).
    s1 = bridge.apply_action(
        {"action_type": "PLACE_BRICK", "row": 0, "col": 0},
        session_id="test_bridge",
    )
    assert s1["turn"] == 1
    assert s1["caps_owned"] == [1, 0]
    assert s1["brick_counts"] == [1, 0]

    # AI move via JSON dispatcher using bundled ridge_v1.json.
    raw = bridge.json_call(
        "ai_move",
        json.dumps(
            {
                "session_id": "test_bridge",
                "agent_spec": "ab-ridge",
                "depth": 2,
                "time_limit_ms": 100.0,
            }
        ),
    )
    res = json.loads(raw)
    assert "action" in res
    assert res["stats"]["agent"] == "AB(Ridge_v1,d=2)"
    assert res["state"]["ply"] == 2


def test_build_pages_bundle(tmp_path: Path) -> None:
    spec = importlib.util.spec_from_file_location(
        "build_pages", REPO_ROOT / "scripts" / "build_pages.py"
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["build_pages"] = mod
    spec.loader.exec_module(mod)

    out = tmp_path / "py"
    manifest = mod.build_pages_bundle(out_dir=out)
    assert "metrason/bridge.py" in manifest["python_files"]
    assert "metrason/game.py" in manifest["python_files"]
    assert "models/ridge_v1.json" in manifest["models"]
    assert (out / "manifest.json").exists()
    assert (out / "metrason" / "bridge.py").exists()
    assert (out / "models" / "ridge_v1.json").exists()
