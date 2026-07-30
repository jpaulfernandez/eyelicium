"""Build label-free V5 category distributions from frozen measurements.

The builder applies the locked V5 rubric to the existing structural, semantic,
and OCR feature matrices. It never reads views, CTR, or any performance target.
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

from thumbnail_signal.v4.config import load_yaml, project_root, sha256_file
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
        "rubric_config": root / "config/v5/rubric.yaml",
        "prompt_config": root / "config/v4/hook-prompts.yaml",
    }
    missing = [
        str(path.relative_to(root)) for path in paths.values() if not path.exists()
    ]
    if missing:
        raise FileNotFoundError(
            "V5 category references require these frozen inputs: "
            + ", ".join(missing)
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
    category: str,
    rubric: dict[str, Any],
) -> None:
    for criterion in rubric["criteria"]:
        if criterion["score"] is not None:
            destination[category][str(criterion["key"])].append(
                round(float(criterion["score"]), 4)
            )
    if rubric["score"] is not None:
        destination[category]["overall"].append(round(float(rubric["score"]), 4))


def main() -> int:
    args = _arguments()
    root = project_root()
    paths = _required(root)
    hashes = _input_hashes(paths)
    rubric_config = load_yaml("config/v5/rubric.yaml")
    output_path = root / str(rubric_config["reference_corpus"]["niche_scores"])
    if not args.force and _is_current(output_path, hashes):
        print("The V5 category rubric reference already matches its inputs.")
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
    declared_categories = {str(value) for value in prompt_config["niches"]}
    combined = np.concatenate(matrices, axis=1)
    names = [*structural_names, *semantic_names, *ocr_names]
    text_index = structural_names.index("textd_box_count")
    references = ReferenceDistributions(
        config_path="config/v5/rubric.yaml",
        structural_path=paths["structural"],
        semantic_path=paths["semantic"],
        ocr_path=paths["ocr"],
    )
    engine = RubricEngine(
        config_path="config/v5/rubric.yaml",
        references=references,
    )
    scores: dict[str, dict[str, list[float]]] = defaultdict(
        lambda: defaultdict(list)
    )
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
        category = str(rows[index].get("category") or "")
        if category in declared_categories and category != "general":
            _append_scores(scores, category, rubric)
        if (index + 1) % 5000 == 0:
            print(f"  V5 rubric rows {index + 1:>6,}/{len(rows):,}", flush=True)

    payload = {
        "schema_version": "thumbnail-signal-v5-rubric-reference-v1",
        "version": str(rubric_config["version"]),
        "created_at": datetime.now(UTC).isoformat(),
        "rows": len(rows),
        "view_labels_used": False,
        "performance_labels_used": False,
        "input_hashes": hashes,
        "band_rule": {
            "needs_attention": "score < first quartile",
            "mixed": "first quartile <= score < third quartile",
            "strong": "score >= third quartile",
        },
        "niches": {
            category: dict(values)
            for category, values in sorted(scores.items())
            if values
        },
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    pending = output_path.with_suffix(".json.pending")
    pending.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    os.replace(pending, output_path)
    print(f"Saved {output_path.relative_to(root)}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FileNotFoundError, OSError, TypeError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(2) from exc
