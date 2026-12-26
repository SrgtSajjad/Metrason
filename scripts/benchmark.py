"""Reproducible round-robin benchmarking suite and ablation report generator for Metrason.

Pure Python stdlib (no numpy/sklearn required).
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import statistics
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from metrason import Env, Game, GameConfig, GameStatus, Player
from metrason.agents import Agent, AlphaBetaAgent, GreedyAgent, RandomAgent, SearchStats
from metrason.evals import DEFAULT_WEIGHTS, FEATURE_NAMES, HeuristicEval, JsonLinearEval

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MODEL_PATH = REPO_ROOT / "models" / "ridge_v1.json"


@dataclass
class AgentStats:
    """Aggregated performance stats for one agent across the tournament."""

    wins: int = 0
    losses: int = 0
    draws: int = 0
    first_wins: int = 0
    first_losses: int = 0
    first_draws: int = 0
    second_wins: int = 0
    second_losses: int = 0
    second_draws: int = 0
    total_moves: int = 0
    total_nodes: int = 0
    total_ms: float = 0.0
    total_depth: int = 0
    total_ebf: float = 0.0
    ebf_samples: int = 0
    end_reasons: Counter[str] = field(default_factory=Counter)

    @property
    def games(self) -> int:
        return self.wins + self.losses + self.draws

    @property
    def win_rate(self) -> float:
        return self.wins / self.games if self.games else 0.0

    @property
    def score_rate(self) -> float:
        return (self.wins + 0.5 * self.draws) / self.games if self.games else 0.0

    @property
    def avg_ms(self) -> float:
        return self.total_ms / self.total_moves if self.total_moves else 0.0

    @property
    def avg_nodes(self) -> float:
        return self.total_nodes / self.total_moves if self.total_moves else 0.0

    @property
    def avg_depth(self) -> float:
        return self.total_depth / self.total_moves if self.total_moves else 0.0

    @property
    def avg_ebf(self) -> float:
        return self.total_ebf / self.ebf_samples if self.ebf_samples else 0.0


def _build_agent_roster(
    *,
    ridge_path: Path,
    time_limit_ms: float,
    seed: int,
    compact: bool = False,
) -> list[tuple[str, Any]]:
    """Return list of (agent_name, factory(match_seed) -> Agent)."""
    heur = HeuristicEval()
    ridge = JsonLinearEval.from_json(ridge_path)

    roster: list[tuple[str, Any]] = [
        ("Random", lambda s: RandomAgent(seed=s, name="Random")),
        ("Greedy(Heuristic)", lambda s: GreedyAgent(heur, seed=s, name="Greedy(Heuristic)")),
        ("Greedy(Ridge_v1)", lambda s: GreedyAgent(ridge, seed=s, name="Greedy(Ridge_v1)")),
        (
            "AB(Heuristic,d=2)",
            lambda _s: AlphaBetaAgent(
                heur, max_depth=2, time_limit_ms=time_limit_ms, name="AB(Heuristic,d=2)"
            ),
        ),
        (
            "AB(Ridge_v1,d=2)",
            lambda _s: AlphaBetaAgent(
                ridge, max_depth=2, time_limit_ms=time_limit_ms, name="AB(Ridge_v1,d=2)"
            ),
        ),
    ]
    if not compact:
        roster.extend(
            [
                (
                    "AB(Heuristic,d=3)",
                    lambda _s: AlphaBetaAgent(
                        heur, max_depth=3, time_limit_ms=time_limit_ms, name="AB(Heuristic,d=3)"
                    ),
                ),
                (
                    "AB(Ridge_v1,d=3)",
                    lambda _s: AlphaBetaAgent(
                        ridge, max_depth=3, time_limit_ms=time_limit_ms, name="AB(Ridge_v1,d=3)"
                    ),
                ),
            ]
        )
    del seed
    return roster


def _play_tracked_match(
    cfg: GameConfig,
    agent0: Agent,
    agent1: Agent,
    seed: int,
    max_plies: int,
) -> tuple[GameStatus, str | None, int | None, int, list[SearchStats], list[SearchStats]]:
    env = Env(cfg)
    state = env.reset(seed=seed)
    agents = (agent0, agent1)
    stats0: list[SearchStats] = []
    stats1: list[SearchStats] = []

    while state.status == GameStatus.ONGOING and state.ply < max_plies:
        actor = state.turn
        action, st = agents[actor].select_action(env.game, state.copy())
        if actor == Player.ORANGE:
            stats0.append(st)
        else:
            stats1.append(st)
        res = env.step(action)
        state = res.state

    if state.status == GameStatus.WIN_ORANGE:
        winner: int | None = int(Player.ORANGE)
    elif state.status == GameStatus.WIN_ROSE:
        winner = int(Player.ROSE)
    else:
        winner = None
    return state.status, state.end_reason, winner, state.ply, stats0, stats1


def _record_agent_match(
    agg: AgentStats,
    *,
    is_first: bool,
    winner: int | None,
    my_color: int,
    end_reason: str | None,
    move_stats: list[SearchStats],
) -> None:
    if winner is None:
        agg.draws += 1
        if is_first:
            agg.first_draws += 1
        else:
            agg.second_draws += 1
    elif winner == my_color:
        agg.wins += 1
        if is_first:
            agg.first_wins += 1
        else:
            agg.second_wins += 1
    else:
        agg.losses += 1
        if is_first:
            agg.first_losses += 1
        else:
            agg.second_losses += 1

    reason = end_reason or "max_plies"
    agg.end_reasons[reason] += 1

    for st in move_stats:
        agg.total_moves += 1
        agg.total_nodes += st.nodes
        agg.total_ms += st.elapsed_ms
        agg.total_depth += st.depth
        if st.depth >= 1 and st.nodes >= 1:
            agg.total_ebf += st.nodes ** (1.0 / st.depth)
            agg.ebf_samples += 1


def run_round_robin(
    *,
    span: int,
    ncaps: int,
    pairs: int,
    time_limit_ms: float,
    max_plies: int,
    seed: int,
    ridge_path: Path,
    compact: bool = False,
) -> tuple[dict[str, AgentStats], list[dict[str, Any]], dict[str, dict[str, Any]], list[int]]:
    """Run color-swapped round-robin tournament across all configured agents."""
    cfg = GameConfig(span=span, ncaps=ncaps, cap_spawn="classic_random")
    roster = _build_agent_roster(
        ridge_path=ridge_path, time_limit_ms=time_limit_ms, seed=seed, compact=compact
    )
    agg: dict[str, AgentStats] = {name: AgentStats() for name, _ in roster}
    match_rows: list[dict[str, Any]] = []
    h2h: dict[str, dict[str, Any]] = {
        a: {b: {"w": 0, "l": 0, "d": 0} for b, _ in roster if b != a} for a, _ in roster
    }
    plies_all: list[int] = []

    match_idx = 0
    for i in range(len(roster)):
        name_a, make_a = roster[i]
        for j in range(i + 1, len(roster)):
            name_b, make_b = roster[j]
            for p in range(pairs):
                spawn_seed = seed * 1000 + p
                # Game 1: A as ORANGE, B as ROSE
                for first_is_a in (True, False):
                    match_idx += 1
                    p_name0, m0 = (name_a, make_a) if first_is_a else (name_b, make_b)
                    p_name1, m1 = (name_b, make_b) if first_is_a else (name_a, make_a)
                    agent0 = m0(seed * 10_000 + match_idx * 2)
                    agent1 = m1(seed * 10_000 + match_idx * 2 + 1)

                    status, reason, winner, plies, st0, st1 = _play_tracked_match(
                        cfg, agent0, agent1, seed=spawn_seed, max_plies=max_plies
                    )
                    plies_all.append(plies)

                    _record_agent_match(
                        agg[p_name0],
                        is_first=True,
                        winner=winner,
                        my_color=int(Player.ORANGE),
                        end_reason=reason,
                        move_stats=st0,
                    )
                    _record_agent_match(
                        agg[p_name1],
                        is_first=False,
                        winner=winner,
                        my_color=int(Player.ROSE),
                        end_reason=reason,
                        move_stats=st1,
                    )

                    if winner is None:
                        h2h[p_name0][p_name1]["d"] += 1
                        h2h[p_name1][p_name0]["d"] += 1
                    elif winner == Player.ORANGE:
                        h2h[p_name0][p_name1]["w"] += 1
                        h2h[p_name1][p_name0]["l"] += 1
                    else:
                        h2h[p_name0][p_name1]["l"] += 1
                        h2h[p_name1][p_name0]["w"] += 1

                    match_rows.append(
                        {
                            "match_id": match_idx,
                            "spawn_seed": spawn_seed,
                            "orange": p_name0,
                            "rose": p_name1,
                            "status": status.name,
                            "end_reason": reason or "max_plies",
                            "plies": plies,
                            "orange_avg_ms": round(
                                statistics.fmean(s.elapsed_ms for s in st0), 3
                            )
                            if st0
                            else 0.0,
                            "rose_avg_ms": round(
                                statistics.fmean(s.elapsed_ms for s in st1), 3
                            )
                            if st1
                            else 0.0,
                            "orange_avg_nodes": round(
                                statistics.fmean(s.nodes for s in st0), 1
                            )
                            if st0
                            else 0.0,
                            "rose_avg_nodes": round(
                                statistics.fmean(s.nodes for s in st1), 1
                            )
                            if st1
                            else 0.0,
                        }
                    )

    return agg, match_rows, h2h, plies_all


def run_ablations(
    *,
    span: int = 6,
    ncaps: int = 3,
    depth: int = 3,
    positions: int = 8,
    seed: int = 42,
) -> list[dict[str, Any]]:
    """Measure node count, cutoffs, TT hits, and speed across Alpha-Beta/TT/ordering toggles."""
    rng = random.Random(seed)
    ev = HeuristicEval()
    cfg = GameConfig(span=span, ncaps=ncaps, cap_spawn="classic_random")
    game = Game(cfg)

    sampled_states = []
    for p_idx in range(positions):
        state = game.new_state(seed=seed * 100 + p_idx)
        target_plies = rng.randint(2, 7)
        for _ in range(target_plies):
            acts = game.legal_actions(state)
            if not acts or state.status != GameStatus.ONGOING:
                break
            game.apply_move(state, rng.choice(acts))
        if state.status == GameStatus.ONGOING:
            sampled_states.append(state)

    configs = [
        ("Negamax (plain)", False, False, False),
        ("Alpha-Beta only", True, False, False),
        ("AB + TT", True, True, False),
        ("AB + Ordering", True, False, True),
        ("AB + TT + Ordering", True, True, True),
    ]

    rows: list[dict[str, Any]] = []
    baseline_nodes = 0.0
    for label, use_ab, use_tt, use_ord in configs:
        nodes_list: list[int] = []
        ms_list: list[float] = []
        cutoffs_list: list[int] = []
        tt_hits_list: list[int] = []

        for st in sampled_states:
            agent = AlphaBetaAgent(
                ev,
                max_depth=depth,
                use_alpha_beta=use_ab,
                use_tt=use_tt,
                use_ordering=use_ord,
                time_limit_ms=None,
            )
            _act, stats = agent.select_action(game, st)
            nodes_list.append(stats.nodes)
            ms_list.append(stats.elapsed_ms)
            cutoffs_list.append(stats.cutoffs)
            tt_hits_list.append(stats.tt_hits)

        avg_nodes = statistics.fmean(nodes_list) if nodes_list else 0.0
        if label == "Negamax (plain)":
            baseline_nodes = avg_nodes
        reduction_pct = (
            ((baseline_nodes - avg_nodes) / baseline_nodes * 100.0) if baseline_nodes > 0 else 0.0
        )
        rows.append(
            {
                "config": label,
                "span": span,
                "depth": depth,
                "positions": len(sampled_states),
                "avg_nodes": round(avg_nodes, 1),
                "reduction_pct": round(reduction_pct, 1),
                "avg_ms": round(statistics.fmean(ms_list), 2) if ms_list else 0.0,
                "avg_cutoffs": round(statistics.fmean(cutoffs_list), 1) if cutoffs_list else 0.0,
                "avg_tt_hits": round(statistics.fmean(tt_hits_list), 1) if tt_hits_list else 0.0,
            }
        )

    return rows


def render_markdown_report(
    *,
    span: int,
    ncaps: int,
    pairs: int,
    time_limit_ms: float,
    seed: int,
    agg: dict[str, AgentStats],
    h2h: dict[str, dict[str, Any]],
    plies_all: list[int],
    ablation_rows: list[dict[str, Any]],
    ridge_model: dict[str, Any],
    elapsed_sec: float,
) -> str:
    """Format benchmark results into a clean Markdown report."""
    ranked = sorted(agg.items(), key=lambda kv: (-kv[1].score_rate, -kv[1].win_rate))
    total_matches = sum(a.games for a in agg.values()) // 2
    avg_plies = statistics.fmean(plies_all) if plies_all else 0.0

    # Aggregate global first-player vs second-player stats and end reasons.
    o_wins = sum(a.first_wins for a in agg.values())
    r_wins = sum(a.second_wins for a in agg.values())
    draws = sum(a.first_draws for a in agg.values())
    end_reasons: Counter[str] = Counter()
    for a in agg.values():
        end_reasons.update(a.end_reasons)

    lines: list[str] = [
        "# 07 — Evaluation & Benchmarking Report",
        "",
        "Auto-generated by [`scripts/benchmark.py`](../scripts/benchmark.py).",
        "",
        "## Setup",
        "",
        f"- **Board config:** `span = {span}`, `ncaps = {ncaps}`, `cap_spawn = \"classic_random\"`",
        f"- **Pairing:** Color-swapped round-robin, `{pairs}` spawn pairs per matchup "
        f"(`{total_matches}` total games)",
        f"- **Search time budget:** `{time_limit_ms:.0f} ms/move` (seed `{seed}`)",
        f"- **Runtime:** `{elapsed_sec:.1f}s` | **Avg game length:** `{avg_plies:.1f}` plies",
        f"- **First vs Second player:** Orange `{o_wins}` wins "
        f"(`{o_wins / max(1, total_matches):.1%}`), Rose `{r_wins}` wins "
        f"(`{r_wins / max(1, total_matches):.1%}`), Draws `{draws}`",
        "",
        "## Leaderboard (Color-Swapped Round-Robin)",
        "",
        "| Rank | Agent | W-L-D | Score % | Win % | 1st (O) W% | 2nd (R) W% | "
        "Avg ms | Avg Nodes | Avg Depth | Avg EBF |",
        "| ---: | --- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]

    for idx, (name, st) in enumerate(ranked, start=1):
        g1 = st.first_wins + st.first_losses + st.first_draws
        g2 = st.second_wins + st.second_losses + st.second_draws
        lines.append(
            f"| {idx} | `{name}` | {st.wins}-{st.losses}-{st.draws} | "
            f"{st.score_rate * 100:.1f}% | {st.win_rate * 100:.1f}% | "
            f"{(st.first_wins / g1 * 100) if g1 else 0:.1f}% | "
            f"{(st.second_wins / g2 * 100) if g2 else 0:.1f}% | "
            f"{st.avg_ms:.2f} | {st.avg_nodes:.0f} | {st.avg_depth:.2f} | {st.avg_ebf:.2f} |"
        )

    lines.extend(
        [
            "",
            "## Head-to-Head Matrix (Row W–L–D vs Column)",
            "",
        ]
    )
    names = [n for n, _ in ranked]
    header = "| Agent | " + " | ".join(f"`{n}`" for n in names) + " |"
    sep = "| --- | " + " | ".join("---:" for _ in names) + " |"
    lines.extend([header, sep])
    for row_name in names:
        cells = []
        for col_name in names:
            if row_name == col_name:
                cells.append("—")
            else:
                rec = h2h[row_name][col_name]
                cells.append(f"{rec['w']}-{rec['l']}-{rec['d']}")
        lines.append(f"| `{row_name}` | " + " | ".join(cells) + " |")

    lines.extend(
        [
            "",
            "## Win-Reason Breakdown (Across All Agent-Games)",
            "",
            "| End Reason | Count | Share |",
            "| --- | ---: | ---: |",
        ]
    )
    total_reason = sum(end_reasons.values())
    for reason, cnt in end_reasons.most_common():
        lines.append(f"| `{reason}` | {cnt} | {cnt / max(1, total_reason) * 100:.1f}% |")

    lines.extend(
        [
            "",
            "## Search Ablation Study",
            "",
            f"Sampled mid-game positions (`span={ablation_rows[0]['span']}`, "
            f"`depth={ablation_rows[0]['depth']}`, `n={ablation_rows[0]['positions']}` positions, "
            "no time limit):",
            "",
            "| Configuration | Avg Nodes | Node Reduction | Avg ms | Avg Cutoffs | Avg TT Hits |",
            "| --- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for row in ablation_rows:
        lines.append(
            f"| {row['config']} | {row['avg_nodes']:.1f} | {row['reduction_pct']:.1f}% | "
            f"{row['avg_ms']:.2f} | {row['avg_cutoffs']:.1f} | {row['avg_tt_hits']:.1f} |"
        )

    meta = ridge_model.get("metadata", {})
    lines.extend(
        [
            "",
            "## ML Model Summary (`models/ridge_v1.json`)",
            "",
            f"- **Training games:** `{meta.get('train_games')}` train / "
            f"`{meta.get('val_games')}` val "
            f"(`{meta.get('train_samples')}` / `{meta.get('val_samples')}` positions, "
            "game-level split)",
            f"- **Regularization (`alpha`):** `{meta.get('alpha')}` | "
            f"**Val MSE:** `{meta.get('val_mse')}` | **Val Sign Accuracy:** "
            f"`{meta.get('val_sign_acc')}`",
            "",
            "| Feature | Heuristic Weight | Ridge v1 Weight (scaled ×10) |",
            "| --- | ---: | ---: |",
        ]
    )
    scale = float(ridge_model.get("scale", 10.0))
    for fname, hw, rw in zip(FEATURE_NAMES, DEFAULT_WEIGHTS, ridge_model["weights"], strict=True):
        lines.append(f"| `{fname}` | {hw:+.2f} | {rw * scale:+.2f} |")

    lines.extend(
        [
            "",
            "## Reproduce",
            "",
            "```bash",
            f"python scripts/benchmark.py --span {span} --ncaps {ncaps} "
            f"--pairs {pairs} --time-limit-ms {time_limit_ms:.0f} --seed {seed}",
            "```",
            "",
        ]
    )
    return "\n".join(lines)


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Metrason round-robin benchmarks & ablations.")
    parser.add_argument("--span", type=int, default=15, help="Board width span.")
    parser.add_argument("--ncaps", type=int, default=3, help="Number of caps.")
    parser.add_argument("--pairs", type=int, default=4, help="Color-swapped pairs per matchup.")
    parser.add_argument("--time-limit-ms", type=float, default=80.0, help="AB time limit (ms).")
    parser.add_argument("--max-plies", type=int, default=180, help="Max plies per match.")
    parser.add_argument("--seed", type=int, default=42, help="RNG seed.")
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL_PATH, help="ML model JSON.")
    parser.add_argument("--out-dir", type=Path, default=REPO_ROOT / "benchmarks")
    parser.add_argument(
        "--report",
        type=Path,
        default=REPO_ROOT / "docs" / "07-evaluation-report.md",
    )
    parser.add_argument(
        "--compact",
        action="store_true",
        help="Skip depth-3 agents (fast smoke run).",
    )
    args = parser.parse_args()

    t0 = time.perf_counter()
    print(
        f"Running round-robin (span={args.span}, ncaps={args.ncaps}, "
        f"pairs={args.pairs}, time_limit={args.time_limit_ms:.0f}ms)..."
    )
    agg, match_rows, h2h, plies_all = run_round_robin(
        span=args.span,
        ncaps=args.ncaps,
        pairs=args.pairs,
        time_limit_ms=args.time_limit_ms,
        max_plies=args.max_plies,
        seed=args.seed,
        ridge_path=args.model,
        compact=args.compact,
    )

    print("Running search ablations (span=6, depth=3)...")
    ablation_rows = run_ablations(
        span=min(args.span, 6), ncaps=args.ncaps, depth=3, positions=8, seed=args.seed
    )
    elapsed_sec = time.perf_counter() - t0

    ridge_model = json.loads(args.model.read_text(encoding="utf-8"))

    args.out_dir.mkdir(parents=True, exist_ok=True)
    write_csv(args.out_dir / "matches.csv", match_rows)
    write_csv(args.out_dir / "ablations.csv", ablation_rows)

    summary = {
        "config": {
            "span": args.span,
            "ncaps": args.ncaps,
            "pairs": args.pairs,
            "time_limit_ms": args.time_limit_ms,
            "seed": args.seed,
            "elapsed_sec": round(elapsed_sec, 2),
        },
        "agents": {
            name: {
                "wins": st.wins,
                "losses": st.losses,
                "draws": st.draws,
                "score_rate": round(st.score_rate, 4),
                "win_rate": round(st.win_rate, 4),
                "avg_ms": round(st.avg_ms, 3),
                "avg_nodes": round(st.avg_nodes, 1),
                "avg_depth": round(st.avg_depth, 2),
                "avg_ebf": round(st.avg_ebf, 2),
                "end_reasons": dict(st.end_reasons),
            }
            for name, st in agg.items()
        },
        "ablations": ablation_rows,
    }
    (args.out_dir / "results.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )

    report_md = render_markdown_report(
        span=args.span,
        ncaps=args.ncaps,
        pairs=args.pairs,
        time_limit_ms=args.time_limit_ms,
        seed=args.seed,
        agg=agg,
        h2h=h2h,
        plies_all=plies_all,
        ablation_rows=ablation_rows,
        ridge_model=ridge_model,
        elapsed_sec=elapsed_sec,
    )
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(report_md, encoding="utf-8")

    print(f"Done in {elapsed_sec:.1f}s -> {args.report} and {args.out_dir}/")


if __name__ == "__main__":
    main()
