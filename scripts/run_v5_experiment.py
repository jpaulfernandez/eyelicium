"""Run the V5 cold-start ablation without changing the V4.1 release.

The experiment uses only image, title, and confirmed-category features at
inference. Channel history is used solely to construct the leakage-safe target
and grouped folds. Public cold-start output remains unavailable unless every
declared gate passes and a separately verified inference bundle is packaged.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
from scipy.stats import spearmanr  # type: ignore[import-untyped]

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from scripts.run_v4_experiment import (
    _aligned_inputs,
    _required,
    _rubric_matrix,
)
from thumbnail_signal.v4.config import (
    load_yaml,
    project_root,
    sha256_file,
)
from thumbnail_signal.v4.evaluation import (
    assert_identical_ablation_folds,
    audit_channel_leakage,
    audit_fold_chronology,
    channel_holdout_folds,
    evaluate_regime_gates,
    one_standard_error_select,
    rolling_chronological_folds,
)
from thumbnail_signal.v4.experiment import (
    OutOfFoldRegression,
    ablation_fold_mae,
    evaluate_against_baseline,
    matrix_hash,
)
from thumbnail_signal.v5.experiment import (
    category_interaction_matrix,
    derived_classification_metrics,
    out_of_fold_category_median,
    out_of_fold_lightgbm,
    out_of_fold_ridge,
    out_of_fold_statistic,
)

RELEASE_SCHEMA = "thumbnail-signal-v5-release-v1"
MODEL_NAMES = (
    "global_median",
    "category_median",
    "fixed_rubric_score",
    "title_and_category_ridge",
    "image_title_category_ridge",
    "category_interaction_ridge",
    "constrained_lightgbm_huber",
)
CONTROL_NAMES = (
    "image_shuffle_within_category",
    "title_image_mismatch",
    "category_shuffle",
    "within_channel_label_permutation",
)


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--bootstrap-resamples", type=int)
    return parser.parse_args()


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _title_features(rows: list[dict[str, Any]]) -> tuple[np.ndarray, list[str]]:
    names = [
        "title_length",
        "title_word_count",
        "title_unique_word_ratio",
        "title_caps_ratio",
        "title_digit_count",
        "title_question",
        "title_exclamation",
        "title_bracket",
    ]
    result = np.zeros((len(rows), len(names)), dtype=np.float32)
    for index, row in enumerate(rows):
        title = str(row.get("title") or "")
        words = re.findall(r"[A-Za-z0-9']+", title)
        letters = [character for character in title if character.isalpha()]
        result[index] = [
            len(title),
            len(words),
            len({word.lower() for word in words}) / max(1, len(words)),
            sum(character.isupper() for character in letters) / max(1, len(letters)),
            sum(character.isdigit() for character in title),
            float("?" in title),
            float("!" in title),
            float(any(character in title for character in "[]()")),
        ]
    return result, names


def _one_hot(
    categories: np.ndarray,
    order: tuple[str, ...],
) -> np.ndarray:
    positions = {category: index for index, category in enumerate(order)}
    result = np.zeros((len(categories), len(order)), dtype=np.float32)
    for row, category in enumerate(categories):
        result[row, positions[str(category)]] = 1.0
    return result


def _rubric_cache(
    *,
    root: Path,
    data: dict[str, Any],
    paths: dict[str, Path],
) -> np.ndarray:
    cache_path = root / "artifacts/v5/cold-start-feature-cache.npz"
    ids = np.asarray([str(row["video_id"]) for row in data["rows"]])
    source_hashes = {
        "structural": sha256_file(paths["structural"]),
        "semantic": sha256_file(paths["semantic"]),
        "ocr": sha256_file(paths["ocr"]),
        "rubric": sha256_file("config/v4/rubric.yaml"),
    }
    if cache_path.exists():
        with np.load(cache_path, allow_pickle=False) as cached:
            cached_hashes = json.loads(str(cached["source_hashes"].item()))
            if (
                np.array_equal(cached["video_ids"].astype(str), ids)
                and cached_hashes == source_hashes
            ):
                print("Loaded verified V5 cold-start feature cache.", flush=True)
                return np.asarray(cached["rubric"], dtype=np.float32)
    rubric = _rubric_matrix(data)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        cache_path,
        video_ids=ids,
        rubric=rubric,
        source_hashes=np.asarray(json.dumps(source_hashes, sort_keys=True)),
    )
    print(f"Saved {cache_path.relative_to(root)}.", flush=True)
    return rubric


def _blocks(
    *,
    root: Path,
    data: dict[str, Any],
    paths: dict[str, Path],
    category_order: tuple[str, ...],
) -> dict[str, Any]:
    rows = data["rows"]
    categories = np.asarray([str(row.get("category") or "general") for row in rows])
    title, title_names = _title_features(rows)
    semantic_names = list(data["semantic_names"])
    semantic_indices = [
        index
        for index, name in enumerate(semantic_names)
        if name != "clip_recent_channel_similarity"
    ]
    semantic = np.asarray(data["semantic"][:, semantic_indices], dtype=np.float32)
    selected_semantic_names = [semantic_names[index] for index in semantic_indices]
    raw = np.concatenate(
        [
            np.asarray(data["structural"], dtype=np.float32),
            semantic,
            np.asarray(data["ocr"], dtype=np.float32),
        ],
        axis=1,
    )
    raw_names = [
        *data["structural_names"],
        *selected_semantic_names,
        *data["ocr_names"],
    ]
    rubric = _rubric_cache(root=root, data=data, paths=paths)
    return {
        "categories": categories,
        "category_order": category_order,
        "title": title,
        "title_names": title_names,
        "raw": raw,
        "raw_names": raw_names,
        "rubric": rubric,
    }


def _matrices(blocks: dict[str, Any]) -> dict[str, np.ndarray]:
    categories = np.asarray(blocks["categories"]).astype(str)
    order = tuple(blocks["category_order"])
    category = _one_hot(categories, order)
    title = np.asarray(blocks["title"], dtype=np.float32)
    raw = np.asarray(blocks["raw"], dtype=np.float32)
    rubric = np.asarray(blocks["rubric"], dtype=np.float32)
    measurement = np.concatenate([title, raw, rubric], axis=1)
    interactions, _order = category_interaction_matrix(
        measurement,
        categories.tolist(),
        category_order=order,
    )
    return {
        "fixed_rubric_score": rubric[:, -1:].copy(),
        "title_and_category_ridge": np.concatenate([title, category], axis=1),
        "image_title_category_ridge": np.concatenate(
            [title, category, raw, rubric], axis=1
        ),
        "category_interaction_ridge": interactions,
        "constrained_lightgbm_huber": interactions,
    }


def _fit(
    name: str,
    *,
    matrices: dict[str, np.ndarray],
    target: np.ndarray,
    categories: np.ndarray,
    folds: Any,
    config: dict[str, Any],
) -> OutOfFoldRegression:
    if name == "global_median":
        return out_of_fold_statistic(target.tolist(), folds)
    if name == "category_median":
        return out_of_fold_category_median(
            target.tolist(),
            categories.tolist(),
            folds,
            minimum_rows=int(config["cold_start"]["calibration"]["minimum_rows"]),
        )
    if name == "constrained_lightgbm_huber":
        return out_of_fold_lightgbm(
            matrices[name],
            target.tolist(),
            folds,
            config["cold_start"]["constrained_lightgbm_huber"],
        )
    return out_of_fold_ridge(
        matrices[name],
        target.tolist(),
        folds,
        alpha=float(config["cold_start"]["ridge_alpha"]),
    )


def _permutation_within(
    values: np.ndarray,
    *,
    seed: int,
) -> np.ndarray:
    rng = np.random.default_rng(seed)
    permutation = np.arange(len(values))
    for value in np.unique(values):
        positions = np.flatnonzero(values == value)
        permutation[positions] = rng.permutation(positions)
    return permutation


def _controlled_blocks(
    blocks: dict[str, Any],
    *,
    kind: str,
    seed: int,
) -> dict[str, Any]:
    changed = {
        key: value.copy() if isinstance(value, np.ndarray) else value
        for key, value in blocks.items()
    }
    categories = np.asarray(blocks["categories"]).astype(str)
    rng = np.random.default_rng(seed)
    if kind == "image_shuffle_within_category":
        permutation = _permutation_within(categories, seed=seed)
        changed["raw"] = blocks["raw"][permutation]
        changed["rubric"] = blocks["rubric"][permutation]
    elif kind == "title_image_mismatch":
        permutation = _permutation_within(categories, seed=seed)
        changed["title"] = blocks["title"][permutation]
        changed_raw = blocks["raw"].copy()
        for name in ("clip_image_title_alignment", "ocr_title_nonduplication"):
            if name in blocks["raw_names"]:
                column = blocks["raw_names"].index(name)
                changed_raw[:, column] = blocks["raw"][permutation, column]
        changed["raw"] = changed_raw
        changed_rubric = blocks["rubric"].copy()
        # Criterion 5 is title-thumbnail complementarity; overall carries 20%.
        original = changed_rubric[:, 4].copy()
        changed_rubric[:, 4] = blocks["rubric"][permutation, 4]
        changed_rubric[:, -1] += 0.20 * (changed_rubric[:, 4] - original)
        changed["rubric"] = changed_rubric
    elif kind == "category_shuffle":
        changed["categories"] = rng.permutation(categories)
    else:
        raise ValueError(f"Unknown feature control: {kind}")
    return changed


def _permuted_target(
    target: np.ndarray,
    groups: np.ndarray,
    *,
    seed: int,
) -> np.ndarray:
    permutation = _permutation_within(groups.astype(str), seed=seed)
    return target[permutation]


def _control_is_applicable(selected: str, control: str) -> bool:
    if control == "within_channel_label_permutation":
        return True
    if control == "category_shuffle":
        return selected in {
            "category_median",
            "title_and_category_ridge",
            "image_title_category_ridge",
            "category_interaction_ridge",
            "constrained_lightgbm_huber",
        }
    return selected in {
        "fixed_rubric_score",
        "image_title_category_ridge",
        "category_interaction_ridge",
        "constrained_lightgbm_huber",
    }


def _evaluate(
    *,
    target: np.ndarray,
    groups: np.ndarray,
    categories: np.ndarray,
    baseline: OutOfFoldRegression,
    candidate: OutOfFoldRegression,
    folds: Any,
    bootstrap_resamples: int,
    chronological: bool,
    minimum_rows: int,
    minimum_channels: int,
) -> dict[str, Any]:
    result = evaluate_against_baseline(
        target=target.tolist(),
        groups=groups.tolist(),
        baseline=baseline,
        candidate=candidate,
        folds=folds,
        bootstrap_resamples=bootstrap_resamples,
        seed=20260727,
        chronological_calibration=chronological,
    )
    mask = (
        baseline.evaluated
        & candidate.evaluated
        & np.isfinite(baseline.prediction)
        & np.isfinite(candidate.prediction)
    )
    result["spearman"] = float(
        spearmanr(target[mask], candidate.prediction[mask]).statistic
    )
    result["derived_classes"] = derived_classification_metrics(
        target=target.tolist(),
        prediction=candidate.prediction.tolist(),
        categories=categories.tolist(),
        groups=groups.tolist(),
        folds=folds,
        minimum_rows=minimum_rows,
        minimum_channels=minimum_channels,
        chronological=chronological,
    )
    result["baseline_derived_classes"] = derived_classification_metrics(
        target=target.tolist(),
        prediction=baseline.prediction.tolist(),
        categories=categories.tolist(),
        groups=groups.tolist(),
        folds=folds,
        minimum_rows=minimum_rows,
        minimum_channels=minimum_channels,
        chronological=chronological,
    )
    return result


def main() -> int:
    args = _arguments()
    root = project_root()
    config = load_yaml("config/v5/empirical.yaml")
    framework = load_yaml("config/v5/framework.yaml")
    release_path = root / str(config["cold_start"]["release_artifact"])
    current = _json(release_path) if release_path.exists() else {}
    if (
        current.get("experiment_status") not in {None, "NOT_EVALUATED"}
        and not args.force
    ):
        print("A V5 evaluation already exists. Pass --force to replace it.")
        return 0
    bootstrap_resamples = int(
        args.bootstrap_resamples or config["evaluation"]["bootstrap_resamples"]
    )
    if bootstrap_resamples < 100:
        raise ValueError("Use at least 100 bootstrap resamples.")

    paths = _required(root)
    data = _aligned_inputs(paths, load_yaml("config/v4/empirical.yaml"))
    rows = data["rows"]
    target = np.asarray(data["target"], dtype=np.float64)
    groups = np.asarray(data["groups"]).astype(str)
    category_order = tuple(framework["categories"].keys())
    blocks = _blocks(
        root=root,
        data=data,
        paths=paths,
        category_order=category_order,
    )
    categories = np.asarray(blocks["categories"]).astype(str)
    matrices = _matrices(blocks)
    print(
        f"Eligible V5 cold-start rows: {len(rows):,} across "
        f"{len(np.unique(groups))} channels.",
        flush=True,
    )

    folds_count = int(config["evaluation"]["folds"])
    primary_folds = channel_holdout_folds(groups.tolist(), n_splits=folds_count)
    secondary_folds = rolling_chronological_folds(
        rows,
        n_splits=folds_count,
        minimum_history=int(config["target"]["minimum_prior_uploads"]),
    )
    if audit_channel_leakage(primary_folds, groups.tolist()):
        raise RuntimeError("Primary V5 folds leak channel labels.")
    if audit_fold_chronology(secondary_folds, rows):
        raise RuntimeError("Secondary V5 folds leak future same-channel rows.")
    assert_identical_ablation_folds({name: primary_folds for name in MODEL_NAMES})
    assert_identical_ablation_folds({name: secondary_folds for name in MODEL_NAMES})

    ladder: dict[str, dict[str, OutOfFoldRegression]] = {
        "entire_channels_held_out": {},
        "rolling_chronological": {},
    }
    ablations: list[dict[str, Any]] = []
    for name in MODEL_NAMES:
        print(f"Fitting V5 ablation: {name}", flush=True)
        primary = _fit(
            name,
            matrices=matrices,
            target=target,
            categories=categories,
            folds=primary_folds,
            config=config,
        )
        secondary = _fit(
            name,
            matrices=matrices,
            target=target,
            categories=categories,
            folds=secondary_folds,
            config=config,
        )
        ladder["entire_channels_held_out"][name] = primary
        ladder["rolling_chronological"][name] = secondary
        matrix = matrices.get(name)
        ablations.append(
            {
                "name": name,
                "features": int(matrix.shape[1]) if matrix is not None else 1,
                "matrix_sha256": (
                    matrix_hash(matrix)
                    if matrix is not None
                    else matrix_hash(primary.prediction.reshape(-1, 1))
                ),
                "primary_fold_mae": primary.fold_mae,
                "secondary_fold_mae": secondary.fold_mae,
            }
        )

    selection = one_standard_error_select(
        ablation_fold_mae(ladder["entire_channels_held_out"]),
        complexity_order=tuple(config["evaluation"]["complexity_order"]),
    )
    selected = str(selection["selected"])
    baseline_name = str(config["cold_start"]["declared_baseline"])
    print(f"One-standard-error selection: {selected}", flush=True)

    minimum_rows = int(config["cold_start"]["calibration"]["minimum_rows"])
    minimum_channels = int(config["cold_start"]["calibration"]["minimum_channels"])
    regime_results: dict[str, Any] = {}
    regime_gates: dict[str, Any] = {}
    all_controls: dict[str, Any] = {}
    for regime_index, (regime, folds, chronological) in enumerate(
        (
            ("entire_channels_held_out", primary_folds, False),
            ("rolling_chronological", secondary_folds, True),
        )
    ):
        baseline = ladder[regime][baseline_name]
        candidate = ladder[regime][selected]
        evaluation = _evaluate(
            target=target,
            groups=groups,
            categories=categories,
            baseline=baseline,
            candidate=candidate,
            folds=folds,
            bootstrap_resamples=bootstrap_resamples,
            chronological=chronological,
            minimum_rows=minimum_rows,
            minimum_channels=minimum_channels,
        )

        controls: dict[str, Any] = {}
        gains: dict[str, float] = {}
        for control_index, control in enumerate(CONTROL_NAMES):
            applicable = _control_is_applicable(selected, control)
            if not applicable:
                controls[control] = {
                    "evaluated": False,
                    "passed": False,
                    "reason": (
                        "The selected model does not contain the feature family "
                        "required by this negative control."
                    ),
                }
                gains[control] = 1.0
                continue
            seed = 20260727 + regime_index * 10 + control_index
            if control == "within_channel_label_permutation":
                control_blocks = blocks
                control_target = _permuted_target(target, groups, seed=seed)
            else:
                control_blocks = _controlled_blocks(blocks, kind=control, seed=seed)
                control_target = target
            control_matrices = (
                matrices if control_blocks is blocks else _matrices(control_blocks)
            )
            control_prediction = _fit(
                selected,
                matrices=control_matrices,
                target=control_target,
                categories=np.asarray(control_blocks["categories"]).astype(str),
                folds=folds,
                config=config,
            )
            control_evaluation = evaluate_against_baseline(
                target=target.tolist(),
                groups=groups.tolist(),
                baseline=baseline,
                candidate=control_prediction,
                folds=folds,
                bootstrap_resamples=bootstrap_resamples,
                seed=seed,
                chronological_calibration=chronological,
            )
            gain = float(control_evaluation["regression"]["relative_improvement"])
            gains[control] = gain
            controls[control] = {
                "evaluated": True,
                "passed": gain <= 0,
                "incremental_mae_gain": gain,
                "ci95": control_evaluation["regression"]["ci95"],
                "removes_claimed_gain": gain <= 0,
            }

        derived = evaluation["derived_classes"]
        baseline_derived = evaluation["baseline_derived_classes"]
        core_gate = evaluate_regime_gates(
            mae_improvement=evaluation["regression"],
            pairwise=evaluation["ranking"]["candidate_pairwise_accuracy"],
            pairwise_lower_bound=evaluation["ranking"]["candidate_ci95"][0],
            baseline_pairwise=evaluation["ranking"]["baseline_pairwise_accuracy"],
            pairwise_improvement_lower_bound=evaluation["ranking"]["improvement"][
                "ci95"
            ][0],
            brier=derived["multiclass_brier"],
            baseline_brier=baseline_derived["multiclass_brier"],
            ece=derived["expected_calibration_error"],
            image_shuffle_incremental_gain=gains["image_shuffle_within_category"],
            mismatch_incremental_gain=gains["title_image_mismatch"],
        )
        all_control_passed = all(bool(row["passed"]) for row in controls.values())
        core_gate["controls"] = {
            "passed": all_control_passed,
            "required": list(CONTROL_NAMES),
        }
        core_gate["passed"] = bool(
            core_gate["regression"]["passed"]
            and core_gate["ranking"]["passed"]
            and core_gate["calibration"]["passed"]
            and all_control_passed
        )
        regime_results[regime] = evaluation
        regime_gates[regime] = core_gate
        all_controls[regime] = controls

    gates_passed = all(bool(gate["passed"]) for gate in regime_gates.values())
    bundle_path = root / str(config["cold_start"]["inference_bundle"])
    bundle_published = bundle_path.exists()
    cold_start_available = bool(gates_passed and bundle_published)

    category_artifact = _json(root / "artifacts/v5/category-reference.json")
    supported = {
        key
        for key, value in category_artifact["categories"].items()
        if value.get("supported")
    }
    fallback_rate = float(
        np.mean([category not in supported for category in categories])
    )
    rubric_coverage = np.mean(np.isfinite(blocks["rubric"]), axis=1)

    output = {
        "schema_version": RELEASE_SCHEMA,
        "version": str(config["version"]),
        "experiment_status": "EVALUATED",
        "evaluated_at": datetime.now(UTC).isoformat(),
        "active_predictive_release": "4.1.0",
        "target": config["target"],
        "cold_start_contract": {
            "allowed_inputs": config["cold_start"]["allowed_inputs"],
            "channel_history_features_allowed": False,
            "declared_baseline": baseline_name,
            "selected_model": selected,
            "one_standard_error": selection,
            "inference_bundle": {
                "published": bundle_published,
                "path": str(config["cold_start"]["inference_bundle"]),
            },
        },
        "rows": len(rows),
        "channels": len(np.unique(groups)),
        "regimes": {
            name: {
                "evaluated": True,
                "passed": bool(regime_gates[name]["passed"]),
                "metrics": regime_results[name],
                "gates": regime_gates[name],
            }
            for name in regime_results
        },
        "ablations": ablations,
        "controls": all_controls,
        "product_utility": {
            "abstention_rate_before_bundle_release": 1.0,
            "mean_framework_measurement_coverage": float(np.mean(rubric_coverage)),
            "category_fallback_rate": fallback_rate,
            "eligible_rows_with_minimum_channel_history": 1.0,
        },
        "outputs": {
            "cold_start_performance": {
                "available": cold_start_available,
                "gate_passed": gates_passed,
                "reason": (
                    "Both V5 evaluation regimes passed and the verified cold-start "
                    "inference bundle is published."
                    if cold_start_available
                    else (
                        "The V5 cold-start gates passed, but no verified inference "
                        "bundle has been packaged."
                        if gates_passed
                        else "One or more independent V5 cold-start gates did not pass."
                    )
                ),
            },
            "personalized_performance": {
                "available": True,
                "gate_passed": True,
                "source_release": "artifacts/v4/release.json",
                "source_model_version": "4.1.0",
                "reason": (
                    "Personalized requests may use the preserved released V4.1 "
                    "contextual model when enough earlier channel history is available."
                ),
            },
        },
        "promotion": {
            "v5_active": cold_start_available,
            "reason": (
                "V5 may be promoted only after its remaining interface and artifact "
                "acceptance gates pass."
                if cold_start_available
                else (
                    "V4.1 remains the active predictive release. The V5 framework and "
                    "category review remain useful while cold-start prediction is withheld."
                )
            ),
        },
        "artifact_hashes": {
            **{
                str(path.relative_to(root)): sha256_file(path)
                for path in paths.values()
            },
            "artifacts/v5/category-reference.json": sha256_file(
                "artifacts/v5/category-reference.json"
            ),
            "artifacts/v5/cold-start-feature-cache.npz": sha256_file(
                "artifacts/v5/cold-start-feature-cache.npz"
            ),
        },
        "config_hashes": {
            "config/v5/framework.yaml": sha256_file("config/v5/framework.yaml"),
            "config/v5/empirical.yaml": sha256_file("config/v5/empirical.yaml"),
            "config/v4/rubric.yaml": sha256_file("config/v4/rubric.yaml"),
        },
    }
    release_path.parent.mkdir(parents=True, exist_ok=True)
    pending = release_path.with_suffix(".json.pending")
    pending.write_text(
        json.dumps(output, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    os.replace(pending, release_path)
    print(
        f"Saved V5 evaluation to {release_path.relative_to(root)}. "
        f"Cold-start available: {cold_start_available}.",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FileNotFoundError, TypeError, ValueError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(2) from exc
