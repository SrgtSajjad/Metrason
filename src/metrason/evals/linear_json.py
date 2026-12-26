"""Pure-Python JSON-loaded linear evaluator (zero numpy/sklearn dependency)."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from metrason.evals.base import terminal_score
from metrason.evals.features import FEATURE_NAMES, extract_features
from metrason.game import Game
from metrason.state import GameState


class JsonLinearEval:
    """Evaluates states with a linear dot product over exported JSON weights."""

    def __init__(
        self,
        weights: Sequence[float],
        feature_names: Sequence[str] = FEATURE_NAMES,
        bias: float = 0.0,
        scale: float = 10.0,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        names = tuple(feature_names)
        if len(weights) != len(names):
            raise ValueError(
                f"weights length ({len(weights)}) must match feature_names length ({len(names)})"
            )
        if names != FEATURE_NAMES:
            # Reorder weights cleanly if every expected feature name is present.
            if set(names) != set(FEATURE_NAMES):
                raise ValueError(
                    f"feature_names mismatch: expected {FEATURE_NAMES}, got {names}"
                )
            weight_map = dict(zip(names, weights, strict=True))
            ordered_weights = [weight_map[n] for n in FEATURE_NAMES]
        else:
            ordered_weights = list(weights)

        self.feature_names: tuple[str, ...] = FEATURE_NAMES
        self.weights: tuple[float, ...] = tuple(float(w) for w in ordered_weights)
        self.bias: float = float(bias)
        self.scale: float = float(scale)
        self.metadata: dict[str, Any] = dict(metadata) if metadata is not None else {}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> JsonLinearEval:
        """Instantiate from a parsed JSON model dictionary."""
        if "weights" not in data:
            raise ValueError("Model JSON missing required key 'weights'")
        return cls(
            weights=data["weights"],
            feature_names=data.get("feature_names", FEATURE_NAMES),
            bias=data.get("bias", 0.0),
            scale=data.get("scale", 10.0),
            metadata=data.get("metadata"),
        )

    @classmethod
    def from_json(cls, path: str | Path) -> JsonLinearEval:
        """Load model weights from a JSON file path."""
        raw = Path(path).read_text(encoding="utf-8")
        return cls.from_dict(json.loads(raw))

    def to_dict(self) -> dict[str, Any]:
        """Serialize model weights and metadata to a JSON-compatible dict."""
        return {
            "version": 1,
            "model": "ridge_linear",
            "feature_names": list(self.feature_names),
            "weights": list(self.weights),
            "bias": self.bias,
            "scale": self.scale,
            "metadata": self.metadata,
        }

    def evaluate(self, game: Game, state: GameState, perspective: int) -> float:
        term = terminal_score(state, perspective)
        if term is not None:
            return term
        feats = extract_features(game, state, perspective)
        raw = self.bias + sum(w * f for w, f in zip(self.weights, feats, strict=True))
        return self.scale * raw
