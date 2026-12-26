"""Pluggable initial cap-spawning strategies."""

from __future__ import annotations

import random
from collections.abc import Callable

from metrason.types import Cap, CapLocation, GameConfig

SpawnFn = Callable[[GameConfig, random.Random], list[Cap]]


def _min_spawn_row(config: GameConfig) -> int:
    """Respect no_cap_on_ground by keeping spawned caps above row 0 when possible."""
    if "no_cap_on_ground" in config.move_filters and config.span >= 2:
        return 1
    return 0


def _spawn_classic_random(config: GameConfig, rng: random.Random) -> list[Cap]:
    """Mirror Metrason_pr.c3p rejection sampling biased near (span/3, 0).

    Out-of-bounds horizontal samples map to FREE_FRINGE caps on the corresponding
    left or right margin of that row. Enforces unique in-pyramid (row, col) and
    unique fringe (row, side) positions.
    """
    span = config.span
    ncaps = config.ncaps
    min_row = _min_spawn_row(config)
    caps: list[Cap] = []
    used_pyramid: set[tuple[int, int]] = set()
    used_fringe: set[tuple[int, str]] = set()

    max_attempts = max(2000, ncaps * span * 200)
    for _ in range(max_attempts):
        if len(caps) == ncaps:
            break
        row = rng.randint(min_row, span - 1)
        c = rng.uniform(0.0, float(span)) - span / 2.0
        accept_prob = 1.0 / (abs(c) + abs(row - span / 3.0) + 1.0)
        if rng.random() > accept_prob:
            continue

        width = span - row
        col = int(round(c + (width - 1) / 2.0))
        if 0 <= col < width:
            if (row, col) in used_pyramid:
                continue
            used_pyramid.add((row, col))
            caps.append(
                Cap(
                    cap_id=len(caps),
                    owner=-1,
                    location=CapLocation.FREE_IN_PYRAMID,
                    row=row,
                    col=col,
                )
            )
        else:
            side = "left" if col < 0 else "right"
            if (row, side) in used_fringe:
                continue
            used_fringe.add((row, side))
            caps.append(
                Cap(
                    cap_id=len(caps),
                    owner=-1,
                    location=CapLocation.FREE_FRINGE,
                    row=row,
                    side=side,
                )
            )

    # Deterministic fallback fill if rejection sampling did not finish (e.g. tiny span).
    if len(caps) < ncaps:
        for row in range(min_row, span):
            for col in range(span - row):
                if len(caps) == ncaps:
                    break
                if (row, col) not in used_pyramid:
                    used_pyramid.add((row, col))
                    caps.append(
                        Cap(
                            cap_id=len(caps),
                            owner=-1,
                            location=CapLocation.FREE_IN_PYRAMID,
                            row=row,
                            col=col,
                        )
                    )
            if len(caps) == ncaps:
                break

    if len(caps) < ncaps:
        for row in range(min_row, span):
            for side in ("left", "right"):
                if len(caps) == ncaps:
                    break
                if (row, side) not in used_fringe:
                    used_fringe.add((row, side))
                    caps.append(
                        Cap(
                            cap_id=len(caps),
                            owner=-1,
                            location=CapLocation.FREE_FRINGE,
                            row=row,
                            side=side,
                        )
                    )
            if len(caps) == ncaps:
                break

    if len(caps) < ncaps:
        raise ValueError(f"Cannot place {ncaps} unique caps on span={span}")

    return caps


def _spawn_symmetric_mirror(config: GameConfig, rng: random.Random) -> list[Cap]:
    """Place caps symmetrically around the pyramid centerline.

    When ncaps is odd, one cap is placed on the centerline of a row with odd width.
    Remaining caps are placed in mirrored left/right pairs.
    """
    span = config.span
    ncaps = config.ncaps
    min_row = _min_spawn_row(config)
    caps: list[Cap] = []
    used_pyramid: set[tuple[int, int]] = set()
    used_fringe: set[tuple[int, str]] = set()

    if ncaps % 2 == 1:
        center_candidates = [
            (r, (span - r - 1) // 2)
            for r in range(min_row, span)
            if (span - r) % 2 == 1
        ]
        # Prefer middle-low rows similar to classic balance.
        row, col = rng.choice(center_candidates)
        used_pyramid.add((row, col))
        caps.append(
            Cap(
                cap_id=0,
                owner=-1,
                location=CapLocation.FREE_IN_PYRAMID,
                row=row,
                col=col,
            )
        )

    pairs_needed = (ncaps - len(caps)) // 2
    pair_candidates: list[tuple[str, int, int | None]] = []
    for r in range(min_row, span):
        width = span - r
        for col in range(width // 2):
            pair_candidates.append(("pyramid", r, col))
        pair_candidates.append(("fringe", r, None))

    if len(pair_candidates) < pairs_needed:
        raise ValueError(f"Cannot place {ncaps} symmetric caps on span={span}")

    # Weight pyramid pairs above fringe pairs to keep most matches inside the pyramid.
    pyramid_only = [p for p in pair_candidates if p[0] == "pyramid"]
    fringe_only = [p for p in pair_candidates if p[0] == "fringe"]
    rng.shuffle(pyramid_only)
    rng.shuffle(fringe_only)
    ordered = pyramid_only + fringe_only

    for kind, row, col in ordered:
        if len(caps) >= ncaps:
            break
        if kind == "pyramid":
            assert col is not None
            mirror_col = span - row - 1 - col
            if (row, col) in used_pyramid or (row, mirror_col) in used_pyramid:
                continue
            used_pyramid.add((row, col))
            used_pyramid.add((row, mirror_col))
            caps.append(
                Cap(
                    cap_id=len(caps),
                    owner=-1,
                    location=CapLocation.FREE_IN_PYRAMID,
                    row=row,
                    col=col,
                )
            )
            caps.append(
                Cap(
                    cap_id=len(caps),
                    owner=-1,
                    location=CapLocation.FREE_IN_PYRAMID,
                    row=row,
                    col=mirror_col,
                )
            )
        else:
            if (row, "left") in used_fringe or (row, "right") in used_fringe:
                continue
            used_fringe.add((row, "left"))
            used_fringe.add((row, "right"))
            caps.append(
                Cap(
                    cap_id=len(caps),
                    owner=-1,
                    location=CapLocation.FREE_FRINGE,
                    row=row,
                    side="left",
                )
            )
            caps.append(
                Cap(
                    cap_id=len(caps),
                    owner=-1,
                    location=CapLocation.FREE_FRINGE,
                    row=row,
                    side="right",
                )
            )

    return caps


def _spawn_fixed(config: GameConfig, rng: random.Random) -> list[Cap]:
    """Place caps at exact coordinates from config.fixed_caps.

    Each entry is either (row, col) for FREE_IN_PYRAMID or (row, "left"|"right")
    for FREE_FRINGE.
    """
    del rng
    if len(config.fixed_caps) != config.ncaps:
        raise ValueError(
            f"fixed_caps length ({len(config.fixed_caps)}) must equal ncaps ({config.ncaps})"
        )

    span = config.span
    caps: list[Cap] = []
    seen_pyramid: set[tuple[int, int]] = set()
    for cap_id, spec in enumerate(config.fixed_caps):
        row, second = spec
        if not (0 <= row < span):
            raise ValueError(f"Cap row {row} out of range for span={span}")
        if isinstance(second, str):
            if second not in ("left", "right"):
                raise ValueError(f"Invalid fringe side {second!r}; expected 'left' or 'right'")
            caps.append(
                Cap(
                    cap_id=cap_id,
                    owner=-1,
                    location=CapLocation.FREE_FRINGE,
                    row=row,
                    side=second,
                )
            )
        else:
            col = second
            if not (0 <= col < span - row):
                raise ValueError(f"Cap ({row}, {col}) out of pyramid bounds for span={span}")
            if (row, col) in seen_pyramid:
                raise ValueError(f"Duplicate in-pyramid cap at ({row}, {col})")
            seen_pyramid.add((row, col))
            caps.append(
                Cap(
                    cap_id=cap_id,
                    owner=-1,
                    location=CapLocation.FREE_IN_PYRAMID,
                    row=row,
                    col=col,
                )
            )
    return caps


SPAWN_STRATEGIES: dict[str, SpawnFn] = {
    "classic_random": _spawn_classic_random,
    "symmetric_mirror": _spawn_symmetric_mirror,
    "fixed": _spawn_fixed,
}


def register_spawn_strategy(name: str, fn: SpawnFn) -> None:
    """Register a custom cap-spawning strategy."""
    SPAWN_STRATEGIES[name] = fn


def spawn_caps(config: GameConfig, rng: random.Random) -> list[Cap]:
    """Spawn initial caps using the strategy named in config.cap_spawn."""
    if config.cap_spawn not in SPAWN_STRATEGIES:
        raise ValueError(
            f"Unknown cap_spawn strategy {config.cap_spawn!r}; "
            f"available: {sorted(SPAWN_STRATEGIES)}"
        )
    return SPAWN_STRATEGIES[config.cap_spawn](config, rng)
