"""Train and evaluate the isolated V5 classification + regression research track."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib  # type: ignore[import-untyped]
import numpy as np
import torch
from sklearn.dummy import (  # type: ignore[import-untyped]
    DummyClassifier,
    DummyRegressor,
)
from sklearn.linear_model import (  # type: ignore[import-untyped]
    LogisticRegression,
    Ridge,
)
from sklearn.metrics import (  # type: ignore[import-untyped]
    balanced_accuracy_score,
    f1_score,
    r2_score,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from scripts.run_v4_experiment import _aligned_inputs, _required
from thumbnail_signal.v4.config import (
    load_yaml,
    project_root,
    sha256_file,
)
from thumbnail_signal.v5.multitask import (
    MultimodalPreprocessor,
    TitleOnlyPreprocessor,
    TrainedMultiTaskModel,
    apply_temperature,
    classification_metrics,
    clustered_bootstrap,
    convention_gap_metrics,
    encode_categories,
    expected_calibration_error,
    fit_temperature,
    predict_multitask_model,
    regression_metrics,
    stratified_channel_folds,
    supported_categories,
    title_features,
    train_multitask_model,
)

EVALUATION_SCHEMA = "thumbnail-signal-v5-multitask-evaluation-v1"
MODEL_SCHEMA = "thumbnail-signal-v5-multitask-model-v1"
CATEGORY_SCHEMA = "thumbnail-signal-youtube-category-labels-v1"


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--device", default="auto")
    parser.add_argument("--folds", type=int)
    parser.add_argument("--epochs", type=int)
    parser.add_argument("--seeds")
    parser.add_argument("--output")
    parser.add_argument("--no-package", action="store_true")
    return parser.parse_args()


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + ".pending")
    pending.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    os.replace(pending, path)


def _ids_hash(values: list[str]) -> str:
    payload = "\n".join(sorted(values)).encode()
    return hashlib.sha256(payload).hexdigest()


def _parse_seeds(value: str | None, configured: list[int]) -> list[int]:
    if value is None:
        return [int(seed) for seed in configured]
    result = [int(item.strip()) for item in value.split(",") if item.strip()]
    if not result:
        raise ValueError("--seeds must contain at least one integer.")
    if len(set(result)) != len(result):
        raise ValueError("--seeds must not contain duplicates.")
    return result


def _probability_matrix(
    estimator: Any,
    features: np.ndarray,
    *,
    class_count: int,
) -> np.ndarray:
    raw = np.asarray(estimator.predict_proba(features), dtype=np.float64)
    result = np.zeros((len(features), class_count), dtype=np.float64)
    for source, class_id in enumerate(estimator.classes_):
        result[:, int(class_id)] = raw[:, source]
    row_sums = result.sum(axis=1, keepdims=True)
    return np.divide(
        result,
        row_sums,
        out=np.full_like(result, 1.0 / class_count),
        where=row_sums > 0,
    )


def _auxiliary_features(
    data: dict[str, Any],
) -> tuple[np.ndarray, tuple[str, ...]]:
    title_surface, title_names = title_features(data["rows"])
    semantic_names = list(map(str, data["semantic_names"]))
    category_conditioned_semantic_features = {
        "clip_visual_hook",
        "clip_niche_similarity",
        "clip_recent_channel_similarity",
    }
    semantic_indices = [
        index
        for index, name in enumerate(semantic_names)
        if name not in category_conditioned_semantic_features
    ]
    semantic = np.asarray(data["semantic"][:, semantic_indices], dtype=np.float32)
    selected_semantic_names = tuple(
        f"semantic.{semantic_names[index]}" for index in semantic_indices
    )
    auxiliary = np.concatenate(
        [
            np.asarray(data["structural"], dtype=np.float32),
            semantic,
            np.asarray(data["ocr"], dtype=np.float32),
            title_surface,
        ],
        axis=1,
    )
    names = (
        *(f"structural.{name}" for name in data["structural_names"]),
        *selected_semantic_names,
        *(f"ocr.{name}" for name in data["ocr_names"]),
        *(f"title.{name}" for name in title_names),
    )
    if auxiliary.shape[1] != len(names):
        raise ValueError("Auxiliary feature names and columns do not align.")
    return auxiliary, tuple(names)


def _subset(values: np.ndarray, mask: np.ndarray) -> np.ndarray:
    result = np.asarray(values)[mask]
    if len(result) != int(mask.sum()):
        raise ValueError("Filtered feature rows are misaligned.")
    return result


def _training_record(trained: TrainedMultiTaskModel) -> dict[str, Any]:
    return {
        "seed": trained.seed,
        "training_loss": trained.training_loss,
        "classification_loss": trained.classification_loss,
        "regression_loss": trained.regression_loss,
        "learned_task_weights": {
            "classification": trained.classification_weight,
            "regression": trained.regression_weight,
        },
        "target_mean": trained.target_mean,
        "target_standard_deviation": trained.target_standard_deviation,
    }


def _package_model(
    *,
    root: Path,
    config: dict[str, Any],
    preprocessor: MultimodalPreprocessor,
    trained_models: list[TrainedMultiTaskModel],
    category_order: tuple[str, ...],
    category_names: list[str],
    auxiliary_names: tuple[str, ...],
    calibration_temperature: float = 1.0,
    gap_bundle: dict[str, Any] | None = None,
) -> tuple[Path, Path]:
    model_path = root / str(config["artifacts"]["model"])
    preprocessor_path = root / str(config["artifacts"]["preprocessor"])
    model_path.parent.mkdir(parents=True, exist_ok=True)
    preprocessor_path.parent.mkdir(parents=True, exist_ok=True)
    model_pending = model_path.with_suffix(model_path.suffix + ".pending")
    preprocessor_pending = preprocessor_path.with_suffix(
        preprocessor_path.suffix + ".pending"
    )
    joblib.dump(preprocessor, preprocessor_pending)
    os.replace(preprocessor_pending, preprocessor_path)
    torch.save(
        {
            "schema_version": MODEL_SCHEMA,
            "version": str(config["version"]),
            "model_kwargs": trained_models[0].model_kwargs,
            "category_order": list(map(str, category_order)),
            "category_names": list(map(str, category_names)),
            "auxiliary_feature_names": list(map(str, auxiliary_names)),
            "calibration_temperature": float(calibration_temperature),
            "convention_gap_target_names": (
                list(gap_bundle["target_names"]) if gap_bundle else []
            ),
            "ensemble": [
                {
                    "seed": trained.seed,
                    "state_dict": trained.state_dict,
                    "target_mean": trained.target_mean,
                    "target_standard_deviation": trained.target_standard_deviation,
                }
                for trained in trained_models
            ],
        },
        model_pending,
    )
    os.replace(model_pending, model_path)
    return model_path, preprocessor_path


def main() -> int:
    args = _arguments()
    root = project_root()
    config_path = root / "config/v5/multitask.yaml"
    config = load_yaml(str(config_path))
    v4_config = load_yaml("config/v4/empirical.yaml")
    category_path = root / str(config["targets"]["classification"]["sidecar"])
    if not category_path.exists():
        raise FileNotFoundError(
            "Official category labels are missing. Run "
            "`uv run python scripts/backfill_youtube_categories.py` first."
        )
    category_artifact = _json(category_path)
    if category_artifact.get("schema_version") != CATEGORY_SCHEMA:
        raise ValueError("The official category sidecar schema is unsupported.")
    if not category_artifact.get("complete"):
        raise ValueError(
            "The official category sidecar is incomplete. Finish the backfill first."
        )

    configured_output = root / str(config["artifacts"]["evaluation"])
    output_path = root / str(args.output) if args.output else configured_output
    if output_path.exists() and not args.force:
        print(f"{output_path.relative_to(root)} already exists. Pass --force.")
        return 0

    folds_count = int(args.folds or config["evaluation"]["folds"])
    epochs = int(args.epochs or config["model"]["epochs"])
    seeds = _parse_seeds(args.seeds, list(config["evaluation"]["seeds"]))
    if folds_count < 2 or epochs < 1:
        raise ValueError("Use at least two folds and one training epoch.")
    canonical = bool(
        folds_count == int(config["evaluation"]["folds"])
        and epochs == int(config["model"]["epochs"])
        and seeds == list(map(int, config["evaluation"]["seeds"]))
        and output_path == configured_output
        and not args.no_package
    )

    paths = _required(root)
    data = _aligned_inputs(paths, v4_config)
    auxiliary, auxiliary_names = _auxiliary_features(data)
    labels_by_video = {
        str(video_id): str(category_id)
        for video_id, category_id in dict(category_artifact["labels"]).items()
    }
    raw_category_ids = [
        labels_by_video.get(str(row["video_id"])) for row in data["rows"]
    ]
    support = supported_categories(
        raw_category_ids,
        data["groups"],
        minimum_rows=int(config["targets"]["classification"]["minimum_rows"]),
        minimum_channels=int(config["targets"]["classification"]["minimum_channels"]),
    )
    if len(support.order) < 2:
        raise ValueError("Fewer than two official categories meet support thresholds.")
    mask = support.mask
    rows = [row for row, keep in zip(data["rows"], mask) if keep]
    target = _subset(np.asarray(data["target"], dtype=np.float64), mask)
    groups = _subset(np.asarray(data["groups"]).astype(str), mask)
    image = _subset(np.asarray(data["image_embeddings"], dtype=np.float32), mask)
    title = _subset(np.asarray(data["title_embeddings"], dtype=np.float32), mask)
    auxiliary = _subset(auxiliary, mask)
    category_ids = [
        str(category_id) for category_id, keep in zip(raw_category_ids, mask) if keep
    ]
    labels = encode_categories(category_ids, support.order)
    video_ids = [str(row["video_id"]) for row in rows]
    category_titles = {
        str(key): str(value)
        for key, value in dict(category_artifact.get("category_titles", {})).items()
    }
    category_names = [
        f"{category_titles.get(category_id, 'Category')} [{category_id}]"
        for category_id in support.order
    ]

    print(
        f"V5-MTL rows: {len(rows):,}; channels: {len(np.unique(groups))}; "
        f"official categories: {len(support.order)}.",
        flush=True,
    )
    folds = stratified_channel_folds(
        labels,
        groups,
        n_splits=folds_count,
        seed=int(config["evaluation"]["random_state"]),
    )
    class_count = len(support.order)
    classification_predictions = {
        "class_prior": np.full((len(rows), class_count), np.nan, dtype=np.float64),
        "logistic_regression": np.full(
            (len(rows), class_count),
            np.nan,
            dtype=np.float64,
        ),
        "multitask_shared_trunk": np.full(
            (len(rows), class_count),
            np.nan,
            dtype=np.float64,
        ),
    }
    regression_predictions = {
        "global_median": np.full(len(rows), np.nan, dtype=np.float64),
        "ridge_regression": np.full(len(rows), np.nan, dtype=np.float64),
        "multitask_shared_trunk": np.full(len(rows), np.nan, dtype=np.float64),
    }
    fold_records: list[dict[str, Any]] = []
    model_settings = dict(config["model"])
    model_settings["epochs"] = epochs
    pca_components = int(config["features"]["pca_components_per_embedding"])

    # Convention gap: title evidence only, predicting measured visual structure.
    gap_config = dict(config.get("convention_gap", {}))
    gap_enabled = bool(gap_config.get("enabled", True))
    structural = _subset(
        np.asarray(data["structural"], dtype=np.float64),
        mask,
    )
    structural_names = tuple(str(name) for name in data["structural_names"])
    title_surface, title_surface_names = title_features(rows)
    gap_components = int(gap_config.get("pca_components", 64))
    gap_alpha = float(gap_config.get("alpha", 100.0))
    gap_predictions = np.full(structural.shape, np.nan, dtype=np.float64)

    for fold_index, fold in enumerate(folds):
        train = np.asarray(fold.train, dtype=int)
        test = np.asarray(fold.test, dtype=int)
        preprocessor = MultimodalPreprocessor(
            pca_components=pca_components,
            random_state=int(config["evaluation"]["random_state"]) + fold_index,
        ).fit(image[train], title[train], auxiliary[train])
        train_features = preprocessor.transform(
            image[train],
            title[train],
            auxiliary[train],
        )
        test_features = preprocessor.transform(
            image[test],
            title[test],
            auxiliary[test],
        )

        class_prior = DummyClassifier(strategy="prior").fit(
            train_features,
            labels[train],
        )
        logistic_settings = config["baselines"]["logistic_regression"]
        logistic = LogisticRegression(
            C=float(logistic_settings["C"]),
            max_iter=int(logistic_settings["max_iter"]),
            class_weight=str(logistic_settings["class_weight"]),
            solver="lbfgs",
        ).fit(train_features, labels[train])
        median = DummyRegressor(strategy="median").fit(
            train_features,
            target[train],
        )
        ridge = Ridge(
            alpha=float(config["baselines"]["ridge_regression"]["alpha"])
        ).fit(train_features, target[train])

        classification_predictions["class_prior"][test] = _probability_matrix(
            class_prior,
            test_features,
            class_count=class_count,
        )
        classification_predictions["logistic_regression"][test] = _probability_matrix(
            logistic,
            test_features,
            class_count=class_count,
        )
        regression_predictions["global_median"][test] = np.asarray(
            median.predict(test_features),
            dtype=np.float64,
        )
        regression_predictions["ridge_regression"][test] = np.asarray(
            ridge.predict(test_features),
            dtype=np.float64,
        )

        seed_probabilities: list[np.ndarray] = []
        seed_regression: list[np.ndarray] = []
        training_records: list[dict[str, Any]] = []
        for seed in seeds:
            trained = train_multitask_model(
                train_features,
                target[train],
                labels[train],
                settings=model_settings,
                seed=seed,
                device=str(args.device),
            )
            probabilities, regression = predict_multitask_model(
                trained,
                test_features,
                batch_size=int(model_settings["batch_size"]),
                device=str(args.device),
            )
            seed_probabilities.append(probabilities)
            seed_regression.append(regression)
            training_records.append(_training_record(trained))
        classification_predictions["multitask_shared_trunk"][test] = np.mean(
            seed_probabilities,
            axis=0,
        )
        regression_predictions["multitask_shared_trunk"][test] = np.mean(
            seed_regression,
            axis=0,
        )

        if gap_enabled:
            gap_preprocessor = TitleOnlyPreprocessor(
                pca_components=gap_components,
                random_state=int(config["evaluation"]["random_state"]) + fold_index,
            ).fit(title[train], title_surface[train])
            gap_train = gap_preprocessor.transform(title[train], title_surface[train])
            gap_test = gap_preprocessor.transform(title[test], title_surface[test])
            gap_target = np.asarray(structural[train], dtype=np.float64)
            column_median = np.nanmedian(gap_target, axis=0)
            column_median = np.where(np.isfinite(column_median), column_median, 0.0)
            filled = np.where(np.isfinite(gap_target), gap_target, column_median)
            gap_predictions[test] = Ridge(alpha=gap_alpha).fit(
                gap_train,
                filled,
            ).predict(gap_test)
        fold_records.append(
            {
                "fold": fold_index,
                "train_rows": len(train),
                "test_rows": len(test),
                "train_channels": len(np.unique(groups[train])),
                "test_channels": len(np.unique(groups[test])),
                "train_video_ids_sha256": _ids_hash(
                    [video_ids[index] for index in train]
                ),
                "test_video_ids_sha256": _ids_hash(
                    [video_ids[index] for index in test]
                ),
                "classification": {
                    name: classification_metrics(
                        labels[test],
                        class_probability[test],
                        class_names=category_names,
                    )
                    for name, class_probability in classification_predictions.items()
                    if np.isfinite(class_probability[test]).all()
                },
                "regression": {
                    name: regression_metrics(
                        target[test],
                        regression_prediction[test],
                        groups[test],
                    )
                    for name, regression_prediction in regression_predictions.items()
                    if np.isfinite(regression_prediction[test]).all()
                },
                "multitask_training": training_records,
            }
        )
        print(
            f"  fold {fold_index + 1}/{len(folds)} complete: "
            f"{len(test):,} held-out rows.",
            flush=True,
        )

    for name, class_values in classification_predictions.items():
        if not np.isfinite(class_values).all():
            raise RuntimeError(f"Classification model {name} left unevaluated rows.")
    for name, regression_values in regression_predictions.items():
        if not np.isfinite(regression_values).all():
            raise RuntimeError(f"Regression model {name} left unevaluated rows.")

    # Cross-fitted temperature: the scalar applied to a fold is fitted only on
    # the out-of-fold predictions of the *other* folds, so it never sees the
    # rows it corrects.
    raw_multitask = classification_predictions["multitask_shared_trunk"]
    calibrated = np.empty_like(raw_multitask)
    fold_temperatures: list[float] = []
    for fold_index, fold in enumerate(folds):
        test = np.asarray(fold.test, dtype=int)
        other = np.setdiff1d(np.arange(len(labels)), test, assume_unique=False)
        temperature = fit_temperature(raw_multitask[other], labels[other])
        calibrated[test] = apply_temperature(raw_multitask[test], temperature)
        fold_temperatures.append(temperature)
    classification_predictions["multitask_calibrated"] = calibrated
    sealed_temperature = fit_temperature(raw_multitask, labels)

    # Held-out probabilities are the only honest basis for a reference
    # distribution: scoring the training corpus with its own model would make
    # every reference thumbnail look more typical than a genuine new upload.
    oof_path = root / "artifacts/v5/multitask-oof-probabilities.npz"
    # numpy appends .npz to any path that lacks it, so write through a handle.
    oof_pending = oof_path.with_name(oof_path.name + ".pending")
    oof_path.parent.mkdir(parents=True, exist_ok=True)
    with oof_pending.open("wb") as handle:
        np.savez_compressed(
            handle,
            video_ids=np.asarray(video_ids, dtype=object),
            calibrated_probabilities=calibrated.astype(np.float32),
            category_order=np.asarray(list(support.order), dtype=object),
            channel_ids=np.asarray(groups, dtype=object),
        )
    os.replace(oof_pending, oof_path)

    classification_results = {
        name: classification_metrics(
            labels,
            probability,
            class_names=category_names,
        )
        for name, probability in classification_predictions.items()
    }
    calibration_report = {
        "method": "cross_fitted_temperature_scaling",
        "sealed_temperature": sealed_temperature,
        "fold_temperatures": fold_temperatures,
        "expected_calibration_error_before": float(
            expected_calibration_error(labels, raw_multitask)
        ),
        "expected_calibration_error_after": float(
            expected_calibration_error(labels, calibrated)
        ),
        "note": (
            "Temperature preserves the ranking, so accuracy and macro F1 are "
            "unchanged. It only makes the published probability honest."
        ),
    }
    regression_results = {
        name: regression_metrics(target, prediction, groups)
        for name, prediction in regression_predictions.items()
    }

    gap_results: dict[str, Any] = {"enabled": gap_enabled}
    if gap_enabled:
        if not np.isfinite(gap_predictions).all():
            raise RuntimeError("The convention-gap head left unevaluated rows.")
        gap_results.update(
            convention_gap_metrics(structural, gap_predictions, structural_names)
        )
        gap_results["method"] = "ridge_on_title_evidence_only"
        gap_results["image_embedding_used"] = False
        gap_results["alpha"] = gap_alpha
        gap_results["pca_components"] = gap_components
        gap_results["input_names"] = [
            f"title_pca_{index}" for index in range(gap_components)
        ] + [f"title.{name}" for name in title_surface_names]

    # Effective sample size is the channel count, not the row count.
    bootstrap = {
        "method": "channel_clustered_bootstrap",
        "note": (
            "Rows within a channel are correlated, so intervals resample "
            "channels. Effective n is the channel count, not the row count."
        ),
        "classification_macro_f1": clustered_bootstrap(
            lambda rows: f1_score(
                labels[rows],
                calibrated[rows].argmax(axis=1),
                average="macro",
                labels=list(range(class_count)),
                zero_division=0,
            ),
            groups,
        ),
        "classification_balanced_accuracy": clustered_bootstrap(
            lambda rows: balanced_accuracy_score(
                labels[rows],
                calibrated[rows].argmax(axis=1),
            ),
            groups,
        ),
        "regression_r2": clustered_bootstrap(
            lambda rows: r2_score(
                target[rows],
                regression_predictions["multitask_shared_trunk"][rows],
            ),
            groups,
        ),
    }
    if gap_enabled and gap_results.get("per_target"):
        best_target = max(
            gap_results["per_target"].items(),
            key=lambda item: item[1]["r2"],
        )[0]
        best_index = structural_names.index(best_target)
        bootstrap["convention_gap_best_target_r2"] = {
            "target": best_target,
            **clustered_bootstrap(
                lambda rows: r2_score(
                    structural[rows, best_index],
                    gap_predictions[rows, best_index],
                ),
                groups,
            ),
        }
    logistic_macro_f1 = float(classification_results["logistic_regression"]["macro_f1"])
    multitask_macro_f1 = float(
        classification_results["multitask_shared_trunk"]["macro_f1"]
    )
    ridge_mae = float(regression_results["ridge_regression"]["mae"])
    multitask_mae = float(regression_results["multitask_shared_trunk"]["mae"])

    packaged: dict[str, Any] = {
        "created": False,
        "reason": "Packaging was disabled for this run.",
    }
    if not args.no_package:
        full_preprocessor = MultimodalPreprocessor(
            pca_components=pca_components,
            random_state=int(config["evaluation"]["random_state"]),
        ).fit(image, title, auxiliary)
        full_features = full_preprocessor.transform(image, title, auxiliary)
        full_models = [
            train_multitask_model(
                full_features,
                target,
                labels,
                settings=model_settings,
                seed=seed,
                device=str(args.device),
            )
            for seed in seeds
        ]
        gap_bundle: dict[str, Any] | None = None
        if gap_enabled:
            gap_full_preprocessor = TitleOnlyPreprocessor(
                pca_components=gap_components,
                random_state=int(config["evaluation"]["random_state"]),
            ).fit(title, title_surface)
            gap_full_target = np.asarray(structural, dtype=np.float64)
            gap_median = np.nanmedian(gap_full_target, axis=0)
            gap_median = np.where(np.isfinite(gap_median), gap_median, 0.0)
            gap_bundle = {
                "preprocessor": gap_full_preprocessor,
                "estimator": Ridge(alpha=gap_alpha).fit(
                    gap_full_preprocessor.transform(title, title_surface),
                    np.where(np.isfinite(gap_full_target), gap_full_target, gap_median),
                ),
                "target_names": list(structural_names),
                "surface_names": list(title_surface_names),
                # Reference spread lets the runtime say how unusual a gap is.
                "target_median": gap_median.tolist(),
                "residual_standard_deviation": np.nanstd(
                    structural - gap_predictions,
                    axis=0,
                ).tolist(),
                "alpha": gap_alpha,
            }
        model_path, preprocessor_path = _package_model(
            root=root,
            config=config,
            preprocessor=full_preprocessor,
            trained_models=full_models,
            category_order=support.order,
            category_names=category_names,
            auxiliary_names=auxiliary_names,
            calibration_temperature=sealed_temperature,
            gap_bundle=gap_bundle,
        )
        packaged = {
            "created": True,
            "research_only": True,
            "model": {
                "path": str(model_path.relative_to(root)),
                "sha256": sha256_file(model_path),
            },
            "preprocessor": {
                "path": str(preprocessor_path.relative_to(root)),
                "sha256": sha256_file(preprocessor_path),
            },
            "ensemble_seeds": seeds,
            "calibration_temperature": sealed_temperature,
            "convention_gap_included": gap_bundle is not None,
        }
        if gap_bundle is not None:
            gap_path = root / "artifacts/v5/convention-gap.joblib"
            gap_pending = gap_path.with_suffix(gap_path.suffix + ".pending")
            joblib.dump(gap_bundle, gap_pending)
            os.replace(gap_pending, gap_path)
            packaged["convention_gap"] = {
                "path": str(gap_path.relative_to(root)),
                "sha256": sha256_file(gap_path),
            }

    source_paths = {
        **paths,
        "category_labels": category_path,
        "multitask_config": config_path,
    }
    output = {
        "schema_version": EVALUATION_SCHEMA,
        "version": str(config["version"]),
        "status": "EVALUATED",
        "protocol": "CANONICAL" if canonical else "NONCANONICAL_OVERRIDE",
        "evaluated_at": datetime.now(UTC).isoformat(),
        "method": {
            "name": str(config["model"]["name"]),
            "shared_representation": True,
            "supervised_classification_trained": True,
            "supervised_regression_trained": True,
            "classification_loss": "class_weighted_cross_entropy",
            "regression_loss": "huber_on_standardized_target",
            "joint_loss_weighting": str(config["model"]["loss_weighting"]),
        },
        "dataset": {
            "rows": len(rows),
            "channels": len(np.unique(groups)),
            "official_category_count": class_count,
            "category_order": list(support.order),
            "category_names": category_names,
            "category_support": {
                category_id: {
                    "rows": support.rows[category_id],
                    "channels": support.channels[category_id],
                    "included": category_id in support.order,
                }
                for category_id in sorted(support.rows)
            },
            "excluded_rows": len(data["rows"]) - len(rows),
            "video_ids_sha256": _ids_hash(video_ids),
        },
        "features": {
            "image_embedding_dimensions": int(image.shape[1]),
            "title_embedding_dimensions": int(title.shape[1]),
            "pca_components_per_embedding": pca_components,
            "auxiliary_dimensions": int(auxiliary.shape[1]),
            "auxiliary_names": list(auxiliary_names),
            "channel_history_used_as_input": False,
            "performance_values_used_as_input": False,
            "framework_score_used_as_target": False,
        },
        "evaluation": {
            "folds": folds_count,
            "split": str(config["evaluation"]["split"]),
            "seeds": seeds,
            "epochs": epochs,
            "device": str(args.device),
            "fold_records": fold_records,
        },
        "results": {
            "classification": classification_results,
            "calibration": calibration_report,
            "regression": regression_results,
            "convention_gap": gap_results,
            "channel_clustered_intervals": bootstrap,
            "joint_vs_single_task_baselines": {
                "classification_macro_f1_difference_vs_logistic": (
                    multitask_macro_f1 - logistic_macro_f1
                ),
                "regression_relative_mae_improvement_vs_ridge": (
                    (ridge_mae - multitask_mae) / ridge_mae if ridge_mae > 0 else 0.0
                ),
            },
        },
        "packaged_model": packaged,
        "product_boundary": dict(config["product_boundary"]),
        "source_hashes": {
            str(path.relative_to(root)): sha256_file(path)
            for path in source_paths.values()
        },
    }
    _write_json(output_path, output)
    print(
        f"Saved {output_path.relative_to(root)}. "
        f"Classification macro-F1={multitask_macro_f1:.4f}; "
        f"regression MAE={multitask_mae:.4f}.",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FileNotFoundError, TypeError, ValueError, RuntimeError) as exc:
        print(str(exc))
        raise SystemExit(2) from exc
