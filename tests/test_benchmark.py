"""Smoke tests for scripts/benchmark.py (pure Python stdlib, runs in CI)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_benchmark_compact_run_and_report_generation(tmp_path: Path) -> None:
    spec = importlib.util.spec_from_file_location(
        "benchmark", REPO_ROOT / "scripts" / "benchmark.py"
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["benchmark"] = mod
    spec.loader.exec_module(mod)

    model_path = REPO_ROOT / "models" / "ridge_v1.json"
    agg, match_rows, h2h, plies_all = mod.run_round_robin(
        span=5,
        ncaps=2,
        pairs=1,
        time_limit_ms=40.0,
        max_plies=60,
        seed=7,
        ridge_path=model_path,
        compact=True,
    )
    assert len(agg) == 5
    # 5 agents choose 2 = 10 pairings * 2 color-swapped games = 20 matches.
    assert len(match_rows) == 20
    assert len(plies_all) == 20

    ablation_rows = mod.run_ablations(span=5, ncaps=2, depth=2, positions=3, seed=7)
    assert len(ablation_rows) == 5
    assert ablation_rows[-1]["avg_nodes"] <= ablation_rows[0]["avg_nodes"]

    ridge_model = json.loads(model_path.read_text(encoding="utf-8"))
    report = mod.render_markdown_report(
        span=5,
        ncaps=2,
        pairs=1,
        time_limit_ms=40.0,
        seed=7,
        agg=agg,
        h2h=h2h,
        plies_all=plies_all,
        ablation_rows=ablation_rows,
        ridge_model=ridge_model,
        elapsed_sec=0.5,
    )
    assert "Leaderboard" in report
    assert "Search Ablation Study" in report
    assert "ML Model Summary" in report
    out_csv = tmp_path / "matches.csv"
    mod.write_csv(out_csv, match_rows)
    assert out_csv.exists()
