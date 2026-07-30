"""Seal niche-level rubric score distributions for quartile bands.

This builder runs only after the structural, frozen CLIP, and real OCR corpus
references exist. It scores the same aligned 42,488 thumbnails without reading
view labels, then stores criterion and overall score distributions for each
declared niche plus a corpus-wide ``general`` fallback.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from thumbnail_signal.v4.config import (
    load_yaml,
    project_root,
    sha256_file,
)
from thumbnail_signal.v4.rubric import ReferenceDistributions, RubricEngine


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--force",
        action="store_true",
        help="Rebuild even when the current artifact hashes match.",
    )
    return parser.parse_args()


def _required(root: Path) -> dict[str, Path]:
    paths = {
        "training": root / "artifacts/data/training_set.json",
        "structural": root / "artifacts/diagnostics/structural-cache.npz",
        "semantic": root / "artifacts/v4/semantic-reference.npz",
        "ocr": root / "artifacts/v4/ocr-reference.npz",
        "rubric_config": root / "config/v4/rubric.yaml",
        "prompt_config": root / "config/v4/hook-prompts.yaml",
    }
    missing = [
        str(path.relative_to(root)) for path in paths.values() if not path.exists()
    ]
    if missing:
        raise FileNotFoundError(
            "Niche quartiles require these frozen inputs: " + ", ".join(missing)
        )
    return paths


def _json_rows(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise TypeError("training_set.json must contain a list")
    return [dict(row) for row in payload]


def _matrix(
    path: Path,
    *,
    matrix_key: str,
    names_key: str,
) -> tuple[np.ndarray, list[str], np.ndarray | None]:
    with np.load(path, allow_pickle=False) as payload:
        matrix = np.asarray(payload[matrix_key], dtype=np.float64)
        names = [str(name) for name in payload[names_key]]
        video_ids = (
            np.asarray(payload["video_ids"]).astype(str)
            if "video_ids" in payload.files
            else None
        )
    if matrix.ndim != 2 or matrix.shape[1] != len(names):
        raise ValueError(f"Reference matrix shape does not match names in {path}")
    return matrix, names, video_ids


def _input_hashes(paths: dict[str, Path]) -> dict[str, str]:
    return {name: sha256_file(path) for name, path in paths.items()}


def _is_current(path: Path, hashes: dict[str, str]) -> bool:
    if not path.exists():
        return False
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return False
    return payload.get("input_hashes") == hashes


def _append_scores(
    destination: dict[str, dict[str, list[float]]],
    niche: str,
    rubric: dict[str, Any],
) -> None:
    for criterion in rubric["criteria"]:
        if criterion["score"] is not None:
            destination[niche][str(criterion["key"])].append(
                round(float(criterion["score"]), 4)
            )
    if rubric["score"] is not None:
        destination[niche]["overall"].append(round(float(rubric["score"]), 4))


def main() -> int:
    args = _arguments()
    root = project_root()
    paths = _required(root)
    hashes = _input_hashes(paths)
    output_path = root / "artifacts/v4/niche-rubric-reference.json"
    if not args.force and _is_current(output_path, hashes):
        print("The v4 niche rubric reference already matches its inputs.")
        return 0

    rows = _json_rows(paths["training"])
    structural, structural_names, _structural_ids = _matrix(
        paths["structural"], matrix_key="S", names_key="names"
    )
    semantic, semantic_names, semantic_ids = _matrix(
        paths["semantic"], matrix_key="values", names_key="names"
    )
    ocr, ocr_names, ocr_ids = _matrix(
        paths["ocr"], matrix_key="values", names_key="names"
    )
    matrices = (structural, semantic, ocr)
    if any(len(matrix) != len(rows) for matrix in matrices):
        raise ValueError("A frozen reference is not aligned to the training set.")
    expected_ids = np.asarray([str(row["video_id"]) for row in rows])
    for label, video_ids in (("semantic", semantic_ids), ("OCR", ocr_ids)):
        if video_ids is None or not np.array_equal(video_ids, expected_ids):
            raise ValueError(f"The {label} reference video ids are misaligned.")

    prompt_config = load_yaml("config/v4/hook-prompts.yaml")
    declared_niches = {str(value) for value in prompt_config["niches"]}
    combined = np.concatenate(matrices, axis=1)
    names = [*structural_names, *semantic_names, *ocr_names]
    text_index = structural_names.index("textd_box_count")
    engine = RubricEngine(
        references=ReferenceDistributions(
            structural_path=paths["structural"],
            semantic_path=paths["semantic"],
            ocr_path=paths["ocr"],
        )
    )
    scores: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for index, values in enumerate(combined):
        raw = {
            name: float(value)
            for name, value in zip(names, values)
            if np.isfinite(value)
        }
        rubric = engine.score(
            raw,
            text_present=bool(structural[index, text_index] > 0),
        )
        _append_scores(scores, "general", rubric)
        niche = str(rows[index].get("category") or "")
        if niche in declared_niches and niche != "general":
            _append_scores(scores, niche, rubric)
        if (index + 1) % 5000 == 0:
            print(f"  rubric bands {index + 1:>6,}/{len(rows):,}", flush=True)

    payload = {
        "schema_version": "4.0.0",
        "created_at": datetime.now(UTC).isoformat(),
        "rows": len(rows),
        "input_hashes": hashes,
        "view_labels_used": False,
        "band_rule": {
            "needs_attention": "score < first quartile",
            "mixed": "first quartile <= score < third quartile",
            "strong": "score >= third quartile",
        },
        "niches": {
            niche: dict(values) for niche, values in sorted(scores.items()) if values
        },
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_suffix(".json.pending")
    temporary.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, output_path)
    print(f"Saved {output_path}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FileNotFoundError, OSError, TypeError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(2) from exc
