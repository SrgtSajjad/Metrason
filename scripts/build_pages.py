"""Package pure-Python metrason package + ML model weights into web/py/ for Pyodide."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_PKG = REPO_ROOT / "src" / "metrason"
DEFAULT_MODEL = REPO_ROOT / "models" / "ridge_v1.json"
DEFAULT_OUT = REPO_ROOT / "web" / "py"


def build_pages_bundle(
    *,
    out_dir: Path = DEFAULT_OUT,
    src_pkg: Path = SRC_PKG,
    model_path: Path = DEFAULT_MODEL,
) -> dict[str, object]:
    """Copy pure-Python package files and JSON model weights into out_dir + manifest.json."""
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    py_files: list[str] = []
    for src_file in sorted(src_pkg.rglob("*.py")):
        rel = src_file.relative_to(src_pkg)
        dest_rel = Path("metrason") / rel
        dest = out_dir / dest_rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_file, dest)
        py_files.append(dest_rel.as_posix())

    models_rel: list[str] = []
    if model_path.exists():
        dest_rel = Path("models") / model_path.name
        dest = out_dir / dest_rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(model_path, dest)
        models_rel.append(dest_rel.as_posix())

    manifest: dict[str, object] = {
        "python_files": py_files,
        "models": models_rel,
        "default_model": models_rel[0] if models_rel else None,
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Build web/py/ Pyodide bundle for GitHub Pages.")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="Output directory.")
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL, help="Model JSON to bundle.")
    args = parser.parse_args()

    manifest = build_pages_bundle(out_dir=args.out, model_path=args.model)
    print(
        f"Built {args.out}: {len(manifest['python_files'])} Python files, "
        f"{len(manifest['models'])} model(s)."
    )


if __name__ == "__main__":
    main()
