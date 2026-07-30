"""Run the versioned v4 ablation ladder on leakage-safe identical folds.

The runner deliberately refuses to start until the frozen semantic and OCR
reference artifacts exist. It writes evaluation evidence only after every
ablation, regime, bootstrap, calibration pass, and permutation control
completes. Public outputs remain unavailable until a separately versioned
inference bundle is packaged, even if an evaluation gate passes.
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

from thumbnail_signal.v4.config import (
    load_yaml,
    project_root,
    sha256_file,
)
from thumbnail_signal.v4.context import (
    PRIOR_OUTCOME_WINDOW,
    RELATIVE_THUMBNAIL_WINDOW,
    prior_performance_vector,
    relative_thumbnail_vectors,
)
from thumbnail_signal.v4.evaluation import (
    assert_identical_ablation_folds,
    audit_channel_leakage,
    audit_chronological_leakage,
    audit_fold_chronology,
    channel_holdout_folds,
    evaluate_regime_gates,
    one_standard_error_select,
    paired_bootstrap_mae_improvement,
    public_output_availability,
    rolling_chronological_folds,
)
from thumbnail_signal.v4.experiment import (
    OutOfFoldRegression,
    ablation_fold_mae,
    evaluate_against_baseline,
    matrix_hash,
    out_of_fold_adaptive_regression,
    out_of_fold_ridge,
)
from thumbnail_signal.v4.labels import build_causal_targets
from thumbnail_signal.v4.rubric import RubricEngine

ABLATIONS = (
    "channel_history_and_age",
    "channel_duration_category_title_topic",
    "baseline_plus_rubric",
    "baseline_plus_frozen_embeddings_and_interactions",
    "full_multimodal",
    "adaptive_history_plus_relative_thumbnail",
)
BASELINE = "channel_duration_category_title_topic"
ADAPTIVE = "adaptive_history_plus_relative_thumbnail"


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ridge-alpha", type=float, default=10.0)
    parser.add_argument("--bootstrap-resamples", type=int, default=2000)
    parser.add_argument("--force", action="store_true")
    return parser.parse_args()


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _required(root: Path) -> dict[str, Path]:
    paths = {
        "training": root / "artifacts/data/training_set.json",
        "enriched": root / "artifacts/data/enriched_videos.json",
        "structural": root / "artifacts/diagnostics/structural-cache.npz",
        "semantic": root / "artifacts/v4/semantic-reference.npz",
        "ocr": root / "artifacts/v4/ocr-reference.npz",
        "embeddings": root / "artifacts/v4/clip-embeddings.npz",
        "niche_rubric": root / "artifacts/v4/niche-rubric-reference.json",
    }
    missing = [
        str(path.relative_to(root)) for path in paths.values() if not path.exists()
    ]
    if missing:
        commands = (
            "uv run python scripts/build_v4_semantic_reference.py --allow-download\n"
            "uv run python scripts/build_v4_ocr_reference.py\n"
            "uv run python scripts/build_v4_niche_reference.py"
        )
        raise FileNotFoundError(
            "The v4 experiment is not runnable until these frozen artifacts exist: "
            f"{', '.join(missing)}.\nBuild them with:\n{commands}"
        )
    return paths


def _npz_matrix(
    path: Path, matrix_key: str, names_key: str
) -> tuple[np.ndarray, list[str], np.ndarray | None]:
    with np.load(path, allow_pickle=False) as payload:
        matrix = np.asarray(payload[matrix_key], dtype=np.float32)
        names = [str(name) for name in payload[names_key]]
        video_ids = (
            np.asarray(payload["video_ids"]).astype(str)
            if "video_ids" in payload.files
            else None
        )
    return matrix, names, video_ids


def _aligned_inputs(paths: dict[str, Path], config: dict[str, Any]) -> dict[str, Any]:
    training = [dict(row) for row in _json(paths["training"])]
    enriched = [dict(row) for row in _json(paths["enriched"])]
    now = datetime.fromisoformat(str(config["evaluation_as_of"]))
    target_rows = build_causal_targets(enriched, now=now)
    assert audit_chronological_leakage(target_rows) == []
    targets = {
        str(row["video_id"]): row
        for row in target_rows
        if row.get("target_y") is not None
    }

    structural, structural_names, _unused = _npz_matrix(
        paths["structural"], "S", "names"
    )
    semantic, semantic_names, semantic_ids = _npz_matrix(
        paths["semantic"], "values", "names"
    )
    ocr, ocr_names, ocr_ids = _npz_matrix(paths["ocr"], "values", "names")
    with np.load(paths["embeddings"], allow_pickle=False) as payload:
        image_embeddings = np.asarray(payload["image_embeddings"], dtype=np.float32)
        title_embeddings = np.asarray(payload["title_embeddings"], dtype=np.float32)
        embedding_ids = np.asarray(payload["video_ids"]).astype(str)

    row_count = len(training)
    matrices = (structural, semantic, ocr, image_embeddings, title_embeddings)
    if any(len(matrix) != row_count for matrix in matrices):
        raise ValueError("A v4 feature artifact is not aligned to the training set.")
    expected_ids = np.asarray([str(row["video_id"]) for row in training])
    for label, ids in (
        ("semantic", semantic_ids),
        ("OCR", ocr_ids),
        ("embedding", embedding_ids),
    ):
        if ids is None or not np.array_equal(ids, expected_ids):
            raise ValueError(f"The {label} artifact video ids are misaligned.")

    selected_indices = [
        index for index, row in enumerate(training) if str(row["video_id"]) in targets
    ]
    rows = [
        {
            **training[index],
            **targets[str(training[index]["video_id"])],
        }
        for index in selected_indices
    ]
    indices = np.asarray(selected_indices, dtype=int)
    return {
        "rows": rows,
        "target": np.asarray([float(row["target_y"]) for row in rows]),
        "groups": np.asarray([str(row["channel_id"]) for row in rows]),
        "structural": structural[indices],
        "structural_names": structural_names,
        "semantic": semantic[indices],
        "semantic_names": semantic_names,
        "ocr": ocr[indices],
        "ocr_names": ocr_names,
        "image_embeddings": image_embeddings[indices],
        "title_embeddings": title_embeddings[indices],
        "all_structural": structural,
        "all_semantic": semantic,
        "all_ocr": ocr,
        "all_video_ids": expected_ids,
    }


def _one_hot(values: list[str]) -> np.ndarray:
    categories = sorted(set(values))
    index = {value: position for position, value in enumerate(categories)}
    matrix = np.zeros((len(values), len(categories)), dtype=np.float32)
    for row, value in enumerate(values):
        matrix[row, index[value]] = 1.0
    return matrix


def _rubric_matrix(data: dict[str, Any]) -> np.ndarray:
    engine = RubricEngine()
    raw_names = [
        *data["structural_names"],
        *data["semantic_names"],
        *data["ocr_names"],
    ]
    raw_matrix = np.concatenate(
        [data["structural"], data["semantic"], data["ocr"]], axis=1
    )
    text_index = data["structural_names"].index("textd_box_count")
    result = np.full((len(raw_matrix), 8), np.nan, dtype=np.float32)
    for index, values in enumerate(raw_matrix):
        raw = {
            name: float(value)
            for name, value in zip(raw_names, values)
            if np.isfinite(value)
        }
        scored = engine.score(
            raw,
            text_present=bool(data["structural"][index, text_index] > 0),
        )
        for criterion_index, criterion in enumerate(scored["criteria"]):
            if criterion["score"] is not None:
                result[index, criterion_index] = float(criterion["score"])
        if scored["score"] is not None:
            result[index, -1] = float(scored["score"])
        if (index + 1) % 5000 == 0:
            print(f"  rubric rows {index + 1:>6,}/{len(raw_matrix):,}", flush=True)
    return result


def _adaptive_context_blocks(data: dict[str, Any]) -> dict[str, np.ndarray]:
    """Build strictly earlier channel outcomes and thumbnail deviations."""
    rows = data["rows"]
    raw = np.concatenate([data["structural"], data["semantic"], data["ocr"]], axis=1)
    all_raw = np.concatenate(
        [data["all_structural"], data["all_semantic"], data["all_ocr"]], axis=1
    )
    index_by_id = {
        str(video_id): index for index, video_id in enumerate(data["all_video_ids"])
    }
    target_by_id = {
        str(row["video_id"]): float(row["target_y"])
        for row in rows
        if row.get("target_y") is not None
    }

    prior_performance = np.full(
        (len(rows), len(prior_performance_vector([]))),
        np.nan,
        dtype=np.float32,
    )
    relative_delta = np.full_like(raw, np.nan, dtype=np.float32)
    relative_summary = np.full(
        (len(rows), len(relative_thumbnail_vectors(raw[0], all_raw[:0])[1])),
        np.nan,
        dtype=np.float32,
    )
    for row_index, row in enumerate(rows):
        history_ids = [
            str(video_id) for video_id in row.get("baseline_history_ids", [])
        ]
        outcomes = [
            target_by_id[video_id]
            for video_id in history_ids[-PRIOR_OUTCOME_WINDOW:]
            if video_id in target_by_id
        ]
        prior_performance[row_index] = prior_performance_vector(outcomes)

        history_indices = [
            index_by_id[video_id]
            for video_id in history_ids[-RELATIVE_THUMBNAIL_WINDOW:]
            if video_id in index_by_id
        ]
        delta, summary = relative_thumbnail_vectors(
            raw[row_index],
            all_raw[np.asarray(history_indices, dtype=int)],
        )
        relative_delta[row_index] = delta
        relative_summary[row_index] = summary
    return {
        "prior_performance": prior_performance,
        "relative_delta": relative_delta,
        "relative_summary": relative_summary,
    }


def _blocks(data: dict[str, Any]) -> dict[str, np.ndarray]:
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
            [[float(row.get("duration_seconds") or 0)] for row in rows],
            dtype=np.float32,
        )
    )
    category = _one_hot([str(row.get("category") or "unknown") for row in rows])
    title = np.asarray(data["title_embeddings"], dtype=np.float32)
    image = np.asarray(data["image_embeddings"], dtype=np.float32)
    interaction = image * title
    rubric = _rubric_matrix(data)
    structural = np.asarray(data["structural"], dtype=np.float32)
    adaptive = _adaptive_context_blocks(data)
    alignment_column = len(data["structural_names"]) + data["semantic_names"].index(
        "clip_image_title_alignment"
    )
    return {
        "history": history,
        "duration": duration,
        "category": category,
        "title": title,
        "image": image,
        "interaction": interaction,
        "rubric": rubric,
        "structural": structural,
        "alignment_column": np.asarray([alignment_column], dtype=np.int64),
        **adaptive,
    }


def _matrix(name: str, blocks: dict[str, np.ndarray]) -> np.ndarray:
    if name == ADAPTIVE:
        selected = [
            blocks["history"],
            blocks["duration"],
            blocks["prior_performance"],
            blocks["relative_delta"],
            blocks["relative_summary"],
        ]
    elif name == "channel_history_and_age":
        selected = [blocks["history"]]
    else:
        baseline = [
            blocks["history"],
            blocks["duration"],
            blocks["category"],
            blocks["title"],
        ]
        if name == BASELINE:
            selected = baseline
        elif name == "baseline_plus_rubric":
            selected = [*baseline, blocks["rubric"]]
        elif name == "baseline_plus_frozen_embeddings_and_interactions":
            selected = [*baseline, blocks["image"], blocks["interaction"]]
        elif name == "full_multimodal":
            selected = [
                *baseline,
                blocks["image"],
                blocks["interaction"],
                blocks["rubric"],
                blocks["structural"],
            ]
        else:
            raise ValueError(f"Unknown ablation: {name}")
    return np.concatenate(selected, axis=1)


def _adaptive_nonvisual_matrix(blocks: dict[str, np.ndarray]) -> np.ndarray:
    return np.concatenate(
        [
            blocks["history"],
            blocks["duration"],
            blocks["prior_performance"],
        ],
        axis=1,
    )


def _adaptive_control_reference_matrix(
    blocks: dict[str, np.ndarray], *, kind: str
) -> np.ndarray:
    if kind == "image_shuffle":
        return _adaptive_nonvisual_matrix(blocks)
    if kind == "title_image_mismatch":
        return _matrix(ADAPTIVE, blocks)
    raise ValueError(f"Unknown control: {kind}")


def _control_matrix(
    selected: str,
    blocks: dict[str, np.ndarray],
    *,
    kind: str,
    seed: int,
) -> np.ndarray | None:
    if selected in {"channel_history_and_age", BASELINE}:
        return None
    rng = np.random.default_rng(seed)
    permutation = rng.permutation(len(blocks["history"]))
    changed = dict(blocks)
    if selected == ADAPTIVE:
        if kind not in {"image_shuffle", "title_image_mismatch"}:
            raise ValueError(f"Unknown control: {kind}")
        if kind == "image_shuffle":
            changed["relative_delta"] = blocks["relative_delta"][permutation]
            changed["relative_summary"] = blocks["relative_summary"][permutation]
        else:
            alignment_column = int(blocks["alignment_column"][0])
            changed_delta = blocks["relative_delta"].copy()
            current_alignment = np.sum(blocks["image"] * blocks["title"], axis=1)
            prior_alignment = (
                current_alignment - blocks["relative_delta"][:, alignment_column]
            )
            mismatched_alignment = np.sum(
                blocks["image"][permutation] * blocks["title"], axis=1
            )
            changed_delta[:, alignment_column] = mismatched_alignment - prior_alignment
            changed["relative_delta"] = changed_delta
    elif kind == "image_shuffle":
        for key in ("image", "interaction", "rubric", "structural"):
            changed[key] = blocks[key][permutation]
    elif kind == "title_image_mismatch":
        if selected == "baseline_plus_rubric":
            return None
        changed["image"] = blocks["image"][permutation]
        changed["interaction"] = changed["image"] * blocks["title"]
        if selected == "full_multimodal":
            changed["rubric"] = blocks["rubric"][permutation]
            changed["structural"] = blocks["structural"][permutation]
    else:
        raise ValueError(f"Unknown control: {kind}")
    return _matrix(selected, changed)


def _fit_ladder(
    blocks: dict[str, np.ndarray],
    target: np.ndarray,
    primary_folds: Any,
    secondary_folds: Any,
    *,
    alpha: float,
    adaptive_settings: dict[str, Any],
) -> tuple[
    dict[str, dict[str, OutOfFoldRegression]],
    list[dict[str, Any]],
]:
    results: dict[str, dict[str, OutOfFoldRegression]] = {
        "entire_channels_held_out": {},
        "rolling_chronological": {},
    }
    artifacts = []
    for name in ABLATIONS:
        print(f"Fitting ablation: {name}", flush=True)
        matrix = _matrix(name, blocks)
        if name == ADAPTIVE:
            primary = out_of_fold_adaptive_regression(
                blocks["history"],
                matrix,
                target.tolist(),
                primary_folds,
                adaptive_settings,
            )
            secondary = out_of_fold_adaptive_regression(
                blocks["history"],
                matrix,
                target.tolist(),
                secondary_folds,
                adaptive_settings,
            )
        else:
            primary = out_of_fold_ridge(
                matrix, target.tolist(), primary_folds, alpha=alpha
            )
            secondary = out_of_fold_ridge(
                matrix, target.tolist(), secondary_folds, alpha=alpha
            )
        results["entire_channels_held_out"][name] = primary
        results["rolling_chronological"][name] = secondary
        artifacts.append(
            {
                "name": name,
                "features": matrix.shape[1],
                "matrix_sha256": matrix_hash(matrix),
                "primary_fold_mae": primary.fold_mae,
                "secondary_fold_mae": secondary.fold_mae,
            }
        )
        del matrix
    return results, artifacts


def _fit_selected_matrix(
    selected: str,
    matrix: np.ndarray,
    blocks: dict[str, np.ndarray],
    target: np.ndarray,
    folds: Any,
    *,
    alpha: float,
    adaptive_settings: dict[str, Any],
) -> OutOfFoldRegression:
    if selected == ADAPTIVE:
        return out_of_fold_adaptive_regression(
            blocks["history"],
            matrix,
            target.tolist(),
            folds,
            adaptive_settings,
        )
    return out_of_fold_ridge(matrix, target.tolist(), folds, alpha=alpha)


def _gate_reason(output: str, passed: bool) -> str:
    if passed:
        return (
            "Evaluation gates passed, but no versioned public inference bundle "
            "has been packaged."
        )
    return f"The v4 evaluation gates for {output.replace('_', ' ')} did not pass."


def main() -> int:
    args = _arguments()
    if args.ridge_alpha <= 0 or args.bootstrap_resamples < 100:
        raise ValueError("Use a positive ridge alpha and at least 100 bootstraps.")
    root = project_root()
    paths = _required(root)
    config = load_yaml("config/v4/empirical.yaml")
    release_path = root / "artifacts/v4/release.json"
    current = _json(release_path)
    if current.get("evaluated_at") and not args.force:
        print("A v4 evaluation already exists. Pass --force to create a new version.")
        return 0

    data = _aligned_inputs(paths, config)
    rows = data["rows"]
    target = data["target"]
    groups = data["groups"]
    print(
        f"Eligible v4 experiment rows: {len(rows):,} across {len(set(groups))} channels"
    )
    model_settings = config.get("model", {}).get(ADAPTIVE, {})
    if not isinstance(model_settings, dict):
        raise TypeError("The adaptive v4 model settings are missing.")
    if int(model_settings.get("prior_outcome_window", 0)) != PRIOR_OUTCOME_WINDOW:
        raise ValueError("The configured prior-outcome window is unsupported.")
    if (
        int(model_settings.get("relative_thumbnail_window", 0))
        != RELATIVE_THUMBNAIL_WINDOW
    ):
        raise ValueError("The configured relative-thumbnail window is unsupported.")
    blocks = _blocks(data)

    folds_count = int(config["evaluation"]["folds"])
    primary_folds = channel_holdout_folds(groups, n_splits=folds_count)
    secondary_folds = rolling_chronological_folds(
        rows,
        n_splits=folds_count,
        minimum_history=int(
            config["target"]["baseline_history"]["minimum_prior_uploads"]
        ),
    )
    if audit_channel_leakage(primary_folds, groups):
        raise RuntimeError("Primary folds leak channel labels.")
    if audit_fold_chronology(secondary_folds, rows):
        raise RuntimeError("Secondary folds leak future same-channel rows.")
    assert_identical_ablation_folds({name: primary_folds for name in ABLATIONS})
    assert_identical_ablation_folds({name: secondary_folds for name in ABLATIONS})

    ladder, ablation_artifacts = _fit_ladder(
        blocks,
        target,
        primary_folds,
        secondary_folds,
        alpha=args.ridge_alpha,
        adaptive_settings=model_settings,
    )
    selection = one_standard_error_select(
        ablation_fold_mae(ladder["entire_channels_held_out"]),
        complexity_order=ABLATIONS,
    )
    selected = str(selection["selected"])
    print(f"One-standard-error selection: {selected}")

    regime_results: dict[str, dict[str, Any]] = {}
    gate_results: dict[str, dict[str, Any]] = {}
    controls: dict[str, dict[str, Any]] = {}
    for regime_name, folds, chronological in (
        ("entire_channels_held_out", primary_folds, False),
        ("rolling_chronological", secondary_folds, True),
    ):
        baseline = ladder[regime_name][BASELINE]
        candidate = ladder[regime_name][selected]
        evaluation = evaluate_against_baseline(
            target=target,
            groups=groups,
            baseline=baseline,
            candidate=candidate,
            folds=folds,
            bootstrap_resamples=args.bootstrap_resamples,
            chronological_calibration=chronological,
        )
        control_results: dict[str, Any] = {}
        gains: dict[str, float] = {}
        matched_control_references: dict[str, OutOfFoldRegression] = {}
        matched_reference_hashes: dict[str, str] = {}
        if selected == ADAPTIVE:
            for kind in ("image_shuffle", "title_image_mismatch"):
                matched_matrix = _adaptive_control_reference_matrix(blocks, kind=kind)
                matched_reference_hashes[kind] = matrix_hash(matched_matrix)
                matched_control_references[kind] = _fit_selected_matrix(
                    selected,
                    matched_matrix,
                    blocks,
                    target,
                    folds,
                    alpha=args.ridge_alpha,
                    adaptive_settings=model_settings,
                )
                del matched_matrix
        for control_index, kind in enumerate(("image_shuffle", "title_image_mismatch")):
            matrix = _control_matrix(
                selected,
                blocks,
                kind=kind,
                seed=20260726 + control_index,
            )
            if matrix is None:
                control_results[kind] = {
                    "evaluated": False,
                    "reason": "The selected ablation has no applicable image interaction.",
                }
                # A positive finite sentinel makes the control gate fail while
                # keeping the sealed JSON standards-compliant.
                gains[kind] = 1.0
                continue
            control_prediction = _fit_selected_matrix(
                selected,
                matrix,
                blocks,
                target,
                folds,
                alpha=args.ridge_alpha,
                adaptive_settings=model_settings,
            )
            matched_control_reference = matched_control_references.get(kind)
            if matched_control_reference is not None:
                mask = (
                    matched_control_reference.evaluated
                    & control_prediction.evaluated
                    & np.isfinite(matched_control_reference.prediction)
                    & np.isfinite(control_prediction.prediction)
                )
                control_improvement = paired_bootstrap_mae_improvement(
                    target[mask],
                    matched_control_reference.prediction[mask],
                    control_prediction.prediction[mask],
                    resamples=args.bootstrap_resamples,
                    seed=20260726 + control_index,
                )
                gain = float(control_improvement["relative_improvement"])
                comparator = (
                    "matched_adaptive_history_without_thumbnail"
                    if kind == "image_shuffle"
                    else "selected_adaptive_with_correct_title_image_pair"
                )
            else:
                control_evaluation = evaluate_against_baseline(
                    target=target,
                    groups=groups,
                    baseline=baseline,
                    candidate=control_prediction,
                    folds=folds,
                    bootstrap_resamples=args.bootstrap_resamples,
                    chronological_calibration=chronological,
                )
                control_improvement = control_evaluation["regression"]
                gain = float(control_improvement["relative_improvement"])
                comparator = BASELINE
            gains[kind] = gain
            control_results[kind] = {
                "evaluated": True,
                "comparator": comparator,
                "incremental_mae_gain": gain,
                "ci95": control_improvement["ci95"],
                "removes_gain": gain <= 0,
                "matrix_sha256": matrix_hash(matrix),
                "comparator_matrix_sha256": matched_reference_hashes.get(kind),
            }
            del matrix

        gate = evaluate_regime_gates(
            mae_improvement=evaluation["regression"],
            pairwise=evaluation["ranking"]["candidate_pairwise_accuracy"],
            pairwise_lower_bound=evaluation["ranking"]["candidate_ci95"][0],
            baseline_pairwise=evaluation["ranking"]["baseline_pairwise_accuracy"],
            pairwise_improvement_lower_bound=evaluation["ranking"]["improvement"][
                "ci95"
            ][0],
            brier=evaluation["calibration"]["candidate_brier"],
            baseline_brier=evaluation["calibration"]["baseline_brier"],
            ece=evaluation["calibration"]["candidate_ece"],
            image_shuffle_incremental_gain=gains["image_shuffle"],
            mismatch_incremental_gain=gains["title_image_mismatch"],
        )
        regime_results[regime_name] = evaluation
        gate_results[regime_name] = gate
        controls[regime_name] = control_results

    availability = public_output_availability(
        gate_results["entire_channels_held_out"],
        gate_results["rolling_chronological"],
    )
    output = {
        "schema_version": str(config["version"]),
        "experiment_status": "EVALUATED",
        "evaluated_at": datetime.now().astimezone().isoformat(),
        "evaluation_as_of": config["evaluation_as_of"],
        "rows": len(rows),
        "channels": len(set(groups)),
        "measurement_references": {
            "structural": {
                "available": True,
                "artifact": "artifacts/diagnostics/structural-cache.npz",
            },
            "semantic": {
                "available": True,
                "artifact": "artifacts/v4/semantic-reference.npz",
            },
            "ocr": {
                "available": True,
                "artifact": "artifacts/v4/ocr-reference.npz",
            },
            "niche_scores": {
                "available": True,
                "artifact": "artifacts/v4/niche-rubric-reference.json",
            },
        },
        "selected_model": {
            "ablation": selected,
            "estimator": (
                "ridge_lightgbm_huber_blend"
                if selected == ADAPTIVE
                else "standard_scaler_plus_ridge"
            ),
            "ridge_alpha": (
                model_settings["history_estimator"]["alpha"]
                if selected == ADAPTIVE
                else args.ridge_alpha
            ),
            "model_settings": model_settings if selected == ADAPTIVE else None,
            "one_standard_error": selection,
            "inference_bundle_published": False,
        },
        "inference_bundle": {
            "published": False,
            "reason": (
                "The evaluation completed, but no versioned public inference "
                "bundle has been packaged."
            ),
        },
        "regimes": {
            name: {
                "evaluated": True,
                "passed": bool(gate_results[name]["passed"]),
                "reason": (
                    "All paired gates passed."
                    if gate_results[name]["passed"]
                    else "One or more paired gates did not pass."
                ),
                "metrics": regime_results[name],
                "gates": gate_results[name],
            }
            for name in regime_results
        },
        "outputs": {
            name: {
                "available": False,
                "gate_passed": bool(passed),
                "reason": _gate_reason(name, bool(passed)),
            }
            for name, passed in availability.items()
        },
        "ablations": ablation_artifacts,
        "gates": gate_results,
        "controls": controls,
        "artifact_hashes": {
            str(path.relative_to(root)): sha256_file(path) for path in paths.values()
        },
        "config_hashes": {
            "config/v4/empirical.yaml": sha256_file(root / "config/v4/empirical.yaml"),
            "config/v4/rubric.yaml": sha256_file(root / "config/v4/rubric.yaml"),
            "config/v4/hook-prompts.yaml": sha256_file(
                root / "config/v4/hook-prompts.yaml"
            ),
        },
    }
    temporary = release_path.with_suffix(".json.pending")
    temporary.write_text(
        json.dumps(output, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, release_path)
    print(f"Saved sealed evaluation to {release_path}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(2) from exc
