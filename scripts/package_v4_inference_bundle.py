"""Fit and publish the verified v4.1 adaptive inference bundle.

The packager refuses to publish unless both sealed evaluation regimes pass.
It stores only JSON plus LightGBM's data-only text representation; no pickle or
other executable object is accepted by the runtime.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from run_v4_experiment import (
    ADAPTIVE,
    _adaptive_context_blocks,
    _aligned_inputs,
    _required,
)

from thumbnail_signal.v4.config import (
    load_yaml,
    project_root,
    sha256_file,
)
from thumbnail_signal.v4.context import (
    DURATION_FEATURE_NAME,
    HISTORY_FEATURE_NAMES,
    PRIOR_PERFORMANCE_FEATURE_NAMES,
    RELATIVE_SUMMARY_FEATURE_NAMES,
    relative_delta_feature_names,
)
from thumbnail_signal.v4.evaluation import channel_holdout_folds
from thumbnail_signal.v4.experiment import (
    fit_adaptive_regression,
    matrix_hash,
    out_of_fold_adaptive_regression,
)
from thumbnail_signal.v4.inference import ADAPTIVE_BUNDLE_SCHEMA_VERSION

BUNDLE_PATH = "artifacts/v4/inference-bundle.json"
RELEASE_PATH = "artifacts/v4/release.json"


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true")
    return parser.parse_args()


def _json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise TypeError(f"{path} must contain a JSON object.")
    return payload


def _matrices(data: dict[str, Any]) -> tuple[np.ndarray, np.ndarray]:
    rows = data["rows"]
    history = np.asarray(
        [
            [
                np.log1p(float(row["age_days"])),
                np.log1p(float(row["expected_baseline_views"])),
                min(len(row["baseline_history_ids"]), 50) / 50.0,
            ]
            for row in rows
        ],
        dtype=np.float32,
    )
    duration = np.log1p(
        np.asarray(
            [[float(row.get("duration_seconds") or 0.0)] for row in rows],
            dtype=np.float32,
        )
    )
    context = _adaptive_context_blocks(data)
    adaptive = np.concatenate(
        [
            history,
            duration,
            context["prior_performance"],
            context["relative_delta"],
            context["relative_summary"],
        ],
        axis=1,
    )
    return history, adaptive


def _feature_names(data: dict[str, Any]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    raw_names = (
        *data["structural_names"],
        *data["semantic_names"],
        *data["ocr_names"],
    )
    adaptive_names = (
        *HISTORY_FEATURE_NAMES,
        DURATION_FEATURE_NAME,
        *PRIOR_PERFORMANCE_FEATURE_NAMES,
        *relative_delta_feature_names(raw_names),
        *RELATIVE_SUMMARY_FEATURE_NAMES,
    )
    return HISTORY_FEATURE_NAMES, adaptive_names


def main() -> int:
    args = _arguments()
    root = project_root()
    release_path = root / RELEASE_PATH
    bundle_path = root / BUNDLE_PATH
    release = _json(release_path)
    regimes = release.get("regimes", {})
    if not all(
        bool(regimes.get(name, {}).get("passed"))
        for name in ("entire_channels_held_out", "rolling_chronological")
    ):
        raise RuntimeError(
            "Both sealed v4 evaluation regimes must pass before packaging."
        )
    selected = release.get("selected_model", {}).get("ablation")
    if selected != ADAPTIVE:
        raise RuntimeError("The sealed v4 model is not the supported adaptive model.")
    if release.get("inference_bundle", {}).get("published") and not args.force:
        print("A v4 inference bundle is already published. Pass --force to replace it.")
        return 0

    config = load_yaml("config/v4/empirical.yaml")
    settings = config.get("model", {}).get(ADAPTIVE)
    if not isinstance(settings, dict):
        raise TypeError("The adaptive v4 model settings are missing.")
    paths = _required(root)
    data = _aligned_inputs(paths, config)
    history, adaptive = _matrices(data)
    history_names, adaptive_names = _feature_names(data)
    if history.shape[1] != len(history_names) or adaptive.shape[1] != len(
        adaptive_names
    ):
        raise RuntimeError("The adaptive bundle feature schema is misaligned.")

    target = np.asarray(data["target"], dtype=np.float64)
    folds = channel_holdout_folds(
        data["groups"], n_splits=int(config["evaluation"]["folds"])
    )
    oof = out_of_fold_adaptive_regression(
        history,
        adaptive,
        target.tolist(),
        folds,
        settings,
    )
    evaluated = oof.evaluated & np.isfinite(oof.prediction)
    residuals = target[evaluated] - oof.prediction[evaluated]
    model = fit_adaptive_regression(history, adaptive, target.tolist(), settings)
    outputs = sorted(
        name
        for name, state in release.get("outputs", {}).items()
        if state.get("gate_passed")
    )
    if not outputs:
        raise RuntimeError("No v4 output passed its sealed evaluation gates.")

    payload = {
        "schema_version": ADAPTIVE_BUNDLE_SCHEMA_VERSION,
        "model_version": str(config["version"]),
        "created_at": datetime.now().astimezone().isoformat(),
        "outputs": outputs,
        "history_component": {
            "feature_names": list(history_names),
            "fill_values": model.history_imputer.statistics_.tolist(),
            "scaler": {
                "mean": model.history_scaler.mean_.tolist(),
                "scale": model.history_scaler.scale_.tolist(),
            },
            "ridge": {
                "coefficients": np.asarray(
                    model.history_ridge.coef_, dtype=np.float64
                ).tolist(),
                "intercept": float(model.history_ridge.intercept_),
            },
            "weight": model.history_weight,
        },
        "adaptive_component": {
            "feature_names": list(adaptive_names),
            "lightgbm_model": model.adaptive_estimator.booster_.model_to_string(),
            "weight": model.adaptive_weight,
        },
        "calibration_residuals": residuals.tolist(),
        "minimum_feature_coverage": 0.90,
        "minimum_history_coverage": 1.0,
        "training": {
            "rows": len(target),
            "channels": len(set(data["groups"])),
            "history_matrix_sha256": matrix_hash(history),
            "adaptive_matrix_sha256": matrix_hash(adaptive),
            "calibration_regime": "entire_channels_held_out",
            "evaluation_artifact_sha256": sha256_file(release_path),
            "config_sha256": sha256_file(root / "config/v4/empirical.yaml"),
        },
    }
    bundle_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_bundle = bundle_path.with_suffix(".json.pending")
    temporary_bundle.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary_bundle, bundle_path)
    bundle_sha256 = sha256_file(bundle_path)

    release["experiment_status"] = "RELEASED"
    release["inference_bundle"] = {
        "published": True,
        "artifact": BUNDLE_PATH,
        "sha256": bundle_sha256,
        "schema_version": ADAPTIVE_BUNDLE_SCHEMA_VERSION,
        "model_version": str(config["version"]),
    }
    release["selected_model"]["inference_bundle_published"] = True
    for name, state in release.get("outputs", {}).items():
        available = bool(state.get("gate_passed")) and name in outputs
        state["available"] = available
        state["reason"] = (
            "The evaluation gates passed and the verified v4.1 bundle is published."
            if available
            else state.get("reason")
        )
    temporary_release = release_path.with_suffix(".json.pending")
    temporary_release.write_text(
        json.dumps(release, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary_release, release_path)
    print(f"Published {bundle_path} ({bundle_sha256})")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FileNotFoundError, TypeError, ValueError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(2) from exc
