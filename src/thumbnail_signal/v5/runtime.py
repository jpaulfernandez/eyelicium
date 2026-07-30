"""Runtime adapter for the isolated V5.1 multi-task research bundle.

The adapter is fail-open with respect to the canonical V5 review: missing or
incompatible experimental artifacts produce an explicit unavailable payload
and never suppress the fixed-rubric result.
"""

from __future__ import annotations

import json
import math
import pickle
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib  # type: ignore[import-untyped]
import numpy as np
import torch
import yaml

from thumbnail_signal.v4.config import (
    load_yaml,
    resolve_project_path,
    sha256_file,
)
from thumbnail_signal.v4.rubric import RubricMeasurement
from thumbnail_signal.v5.multitask import (
    MultimodalPreprocessor,
    TrainedMultiTaskModel,
    apply_temperature,
    predict_multitask_model,
    title_features,
)
from thumbnail_signal.v5.taxonomy import (
    CategoryMixture,
    TaxonomyUnavailable,
    category_taxonomy,
    fit_reference,
)

MODEL_SCHEMA = "thumbnail-signal-v5-multitask-model-v1"
EVALUATION_SCHEMA = "thumbnail-signal-v5-multitask-evaluation-v1"
RUNTIME_CONFIG = "config/v5/multitask-runtime.yaml"
RUNTIME_VERSION = "5.1.0-experimental"


class ExperimentalModelUnavailable(RuntimeError):
    """Raised when the versioned research bundle cannot be used safely."""


@dataclass(frozen=True)
class RuntimeBundle:
    version: str
    model_path: Path
    preprocessor_path: Path
    evaluation_path: Path
    model_sha256: str
    preprocessor_sha256: str
    evaluation_sha256: str
    category_order: tuple[str, ...]
    category_names: tuple[str, ...]
    auxiliary_feature_names: tuple[str, ...]
    preprocessor: MultimodalPreprocessor
    models: tuple[TrainedMultiTaskModel, ...]
    classification_metrics: dict[str, Any]
    regression_metrics: dict[str, Any]
    calibration_temperature: float
    calibration: dict[str, Any]
    intervals: dict[str, Any]
    gap: dict[str, Any] | None
    gap_metrics: dict[str, Any]
    gap_sha256: str | None


def _artifact_path(config: dict[str, Any], name: str) -> Path:
    return resolve_project_path(str(config["artifacts"][name]["path"]))


def _verify_artifact(config: dict[str, Any], name: str) -> tuple[Path, str]:
    path = _artifact_path(config, name)
    if not path.is_file():
        raise ExperimentalModelUnavailable(
            f"The experimental {name} artifact is unavailable."
        )
    expected = str(config["artifacts"][name]["sha256"])
    actual = sha256_file(path)
    if actual != expected:
        raise ExperimentalModelUnavailable(
            f"The experimental {name} artifact failed its integrity check."
        )
    return path, actual


def _load_json(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ExperimentalModelUnavailable(
            "The experimental evaluation artifact could not be read."
        ) from exc
    if not isinstance(payload, dict):
        raise ExperimentalModelUnavailable(
            "The experimental evaluation artifact must contain an object."
        )
    return payload


def _trained_member(
    member: dict[str, Any],
    model_kwargs: dict[str, int | float],
) -> TrainedMultiTaskModel:
    state_dict = member.get("state_dict")
    if not isinstance(state_dict, dict) or not all(
        isinstance(key, str) and isinstance(value, torch.Tensor)
        for key, value in state_dict.items()
    ):
        raise ExperimentalModelUnavailable(
            "The experimental model contains an invalid state dictionary."
        )
    return TrainedMultiTaskModel(
        state_dict=state_dict,
        model_kwargs=model_kwargs,
        target_mean=float(member["target_mean"]),
        target_standard_deviation=float(member["target_standard_deviation"]),
        training_loss=math.nan,
        classification_loss=math.nan,
        regression_loss=math.nan,
        classification_weight=math.nan,
        regression_weight=math.nan,
        seed=int(member["seed"]),
    )


@lru_cache(maxsize=1)
def runtime_bundle() -> RuntimeBundle:
    config = load_yaml(RUNTIME_CONFIG)
    if not bool(config.get("enabled")):
        raise ExperimentalModelUnavailable(
            "The experimental model is disabled by runtime configuration."
        )
    evaluation_path, evaluation_hash = _verify_artifact(config, "evaluation")
    model_path, model_hash = _verify_artifact(config, "model")
    preprocessor_path, preprocessor_hash = _verify_artifact(config, "preprocessor")

    evaluation = _load_json(evaluation_path)
    if evaluation.get("schema_version") != EVALUATION_SCHEMA:
        raise ExperimentalModelUnavailable(
            "The experimental evaluation schema is unsupported."
        )
    if evaluation.get("status") != "EVALUATED":
        raise ExperimentalModelUnavailable(
            "The experimental model has no completed evaluation."
        )

    try:
        model_payload = torch.load(
            model_path,
            map_location="cpu",
            weights_only=True,
        )
        preprocessor = joblib.load(preprocessor_path)
    except (
        EOFError,
        OSError,
        pickle.UnpicklingError,
        RuntimeError,
        TypeError,
        ValueError,
        yaml.YAMLError,
    ) as exc:
        raise ExperimentalModelUnavailable(
            "The experimental model bundle could not be loaded."
        ) from exc
    if not isinstance(model_payload, dict):
        raise ExperimentalModelUnavailable(
            "The experimental model bundle must contain an object."
        )
    if model_payload.get("schema_version") != MODEL_SCHEMA:
        raise ExperimentalModelUnavailable(
            "The experimental model schema is unsupported."
        )
    if not isinstance(preprocessor, MultimodalPreprocessor):
        raise ExperimentalModelUnavailable(
            "The experimental preprocessor type is unsupported."
        )

    raw_model_kwargs = model_payload.get("model_kwargs")
    if not isinstance(raw_model_kwargs, dict):
        raise ExperimentalModelUnavailable(
            "The experimental model architecture is missing."
        )
    model_kwargs = {
        "input_dim": int(raw_model_kwargs["input_dim"]),
        "class_count": int(raw_model_kwargs["class_count"]),
        "hidden_dim": int(raw_model_kwargs["hidden_dim"]),
        "bottleneck_dim": int(raw_model_kwargs["bottleneck_dim"]),
        "dropout": float(raw_model_kwargs["dropout"]),
    }
    raw_members = model_payload.get("ensemble")
    if not isinstance(raw_members, list) or not raw_members:
        raise ExperimentalModelUnavailable("The experimental model ensemble is empty.")
    models = tuple(
        _trained_member(dict(member), model_kwargs)
        for member in raw_members
        if isinstance(member, dict)
    )
    if len(models) != len(raw_members):
        raise ExperimentalModelUnavailable(
            "The experimental model ensemble contains an invalid member."
        )

    try:
        results = evaluation["results"]
        # Published metrics come from the calibrated arm, because the
        # calibrated probability is what the interface shows.
        classification_metrics = dict(
            results["classification"].get(
                "multitask_calibrated",
                results["classification"]["multitask_shared_trunk"],
            )
        )
        regression_metrics = dict(results["regression"]["multitask_shared_trunk"])
        calibration = dict(results.get("calibration", {}))
        intervals = dict(results.get("channel_clustered_intervals", {}))
        gap_metrics = dict(results.get("convention_gap", {}))
    except (KeyError, TypeError, ValueError) as exc:
        raise ExperimentalModelUnavailable(
            "The experimental validation metrics are incomplete."
        ) from exc

    temperature = float(
        model_payload.get("calibration_temperature")
        or calibration.get("sealed_temperature")
        or 1.0
    )
    if not math.isfinite(temperature) or temperature <= 0:
        raise ExperimentalModelUnavailable(
            "The experimental calibration temperature is invalid."
        )

    gap_bundle: dict[str, Any] | None = None
    gap_hash: str | None = None
    if "convention_gap" in dict(config.get("artifacts", {})):
        gap_path, gap_hash = _verify_artifact(config, "convention_gap")
        try:
            loaded = joblib.load(gap_path)
        except (EOFError, OSError, pickle.UnpicklingError, ValueError) as exc:
            raise ExperimentalModelUnavailable(
                "The convention-gap bundle could not be loaded."
            ) from exc
        if not isinstance(loaded, dict) or "estimator" not in loaded:
            raise ExperimentalModelUnavailable(
                "The convention-gap bundle is malformed."
            )
        gap_bundle = loaded

    category_order = tuple(map(str, model_payload.get("category_order", ())))
    category_names = tuple(map(str, model_payload.get("category_names", ())))
    auxiliary_names = tuple(map(str, model_payload.get("auxiliary_feature_names", ())))
    if not (len(category_order) == len(category_names) == model_kwargs["class_count"]):
        raise ExperimentalModelUnavailable(
            "The experimental category metadata is inconsistent."
        )
    if not auxiliary_names:
        raise ExperimentalModelUnavailable(
            "The experimental auxiliary feature contract is empty."
        )

    return RuntimeBundle(
        version=str(model_payload["version"]),
        model_path=model_path,
        preprocessor_path=preprocessor_path,
        evaluation_path=evaluation_path,
        model_sha256=model_hash,
        preprocessor_sha256=preprocessor_hash,
        evaluation_sha256=evaluation_hash,
        category_order=category_order,
        category_names=category_names,
        auxiliary_feature_names=auxiliary_names,
        preprocessor=preprocessor,
        models=models,
        classification_metrics=classification_metrics,
        regression_metrics=regression_metrics,
        calibration_temperature=temperature,
        calibration=calibration,
        intervals=intervals,
        gap=gap_bundle,
        gap_metrics=gap_metrics,
        gap_sha256=gap_hash,
    )


def _auxiliary_vector(
    measurement: RubricMeasurement,
    title: str,
    names: tuple[str, ...],
) -> tuple[np.ndarray, list[str]]:
    title_values, title_names = title_features([{"title": title}])
    title_map = {
        name: float(title_values[0, index]) for index, name in enumerate(title_names)
    }
    row: list[float] = []
    missing: list[str] = []
    for full_name in names:
        prefix, separator, feature_name = full_name.partition(".")
        if not separator or prefix not in {"structural", "semantic", "ocr", "title"}:
            raise ExperimentalModelUnavailable(
                f"Unsupported experimental feature contract: {full_name}."
            )
        source = title_map if prefix == "title" else measurement.raw_values
        no_detected_text = (
            prefix == "ocr"
            and float(measurement.raw_values.get("textd_box_count", 0.0)) <= 0.0
        )
        value = None if no_detected_text else source.get(feature_name)
        if value is None or not math.isfinite(float(value)):
            row.append(math.nan)
            missing.append(full_name)
        else:
            row.append(float(value))
    return np.asarray([row], dtype=np.float32), missing


def _unavailable(reason: str) -> dict[str, Any]:
    return {
        "available": False,
        "status": "unavailable",
        "version": RUNTIME_VERSION,
        "reason": reason,
        "classification": None,
        # Keep the reason attached to each creator-facing check. Returning
        # ``None`` here made the interface unable to distinguish "the model
        # did not run" from "the model ran and found no clear difference".
        "category_fit": {"available": False, "reason": reason},
        "convention_gap": {"available": False, "reason": reason},
        "regression": None,
        "decision_role": "research_only",
        "rubric_affected": False,
    }


# Plain-language names for the measurements the interface is allowed to show.
GAP_COPY: dict[str, tuple[str, str, str]] = {
    "textd_box_count": ("separate pieces of text", "more", "fewer"),
    "textd_area_frac": ("space given to text", "more", "less"),
    "textd_max_height_frac": ("text size", "bigger", "smaller"),
    "face_count": ("faces", "more", "fewer"),
    "face_max_area_frac": ("face size", "bigger", "smaller"),
    "face_confidence_max": ("a clearly visible face", "more", "less"),
    "clutter_region_count": ("busy areas", "more", "fewer"),
    "clutter_jpeg_density": ("fine detail", "more", "less"),
    "legibility_ssim_120": ("detail that survives at phone size", "more", "less"),
    "legibility_edge_retention": ("crisp edges at phone size", "more", "less"),
    "sal_coverage": ("area that pulls the eye", "more", "less"),
    "sal_gini": ("concentration of attention", "more", "less"),
    "sal_top_blob_frac": ("dominance of one focal area", "more", "less"),
    "sal_blob_count": ("competing focal areas", "more", "fewer"),
    "sal_centroid_offset": ("off-centre framing", "more", "less"),
    "fg_delta_e76": ("colour separation from the background", "more", "less"),
    "fg_delta_lightness": ("brightness separation", "more", "less"),
    "fg_delta_chroma": ("colour intensity separation", "more", "less"),
}


def _gap_rows(
    bundle: RuntimeBundle,
    measurement: RubricMeasurement,
    title: str,
    *,
    minimum_z: float,
    maximum_rows: int,
) -> dict[str, Any]:
    """Compare measured structure with what titles like this usually carry."""
    gap = bundle.gap
    if gap is None:
        return {"available": False, "reason": "The convention model is not loaded."}
    if measurement.semantic.title_embedding is None:
        return {"available": False, "reason": "The title embedding is unavailable."}
    surface, _ = title_features([{"title": title}])
    features = gap["preprocessor"].transform(
        np.asarray([measurement.semantic.title_embedding], dtype=np.float32),
        surface,
    )
    expected = np.asarray(gap["estimator"].predict(features), dtype=np.float64)[0]
    names = [str(name) for name in gap["target_names"]]
    spread = np.asarray(gap["residual_standard_deviation"], dtype=np.float64)
    per_target = dict(bundle.gap_metrics.get("per_target", {}))

    rows: list[dict[str, Any]] = []
    for index, name in enumerate(names):
        raw = measurement.raw_values.get(name)
        if raw is None or not math.isfinite(float(raw)):
            continue
        # Only report measurements the model can actually anticipate.
        quality = per_target.get(name)
        if not quality or float(quality.get("r2", 0.0)) <= 0.02:
            continue
        deviation = float(spread[index])
        if not math.isfinite(deviation) or deviation <= 0:
            continue
        z = (float(raw) - float(expected[index])) / deviation
        if abs(z) < minimum_z:
            continue
        copy = GAP_COPY.get(name)
        if copy is None:
            continue
        noun, more_word, less_word = copy
        rows.append(
            {
                "measurement": name,
                "label": noun,
                "direction": "more" if z > 0 else "less",
                "direction_word": more_word if z > 0 else less_word,
                "sentence": (
                    f"Titles like yours usually carry {less_word if z > 0 else more_word} "
                    f"{noun}. Yours has {more_word if z > 0 else less_word}."
                ),
                "measured": round(float(raw), 6),
                "expected": round(float(expected[index]), 6),
                "z": round(float(z), 3),
                "held_out_r2": round(float(quality["r2"]), 4),
            }
        )
    rows.sort(key=lambda item: -abs(float(item["z"])))
    return {
        "available": True,
        "reason": None,
        "rows": rows[:maximum_rows],
        "considered": len(names),
        "reportable": len(rows),
        "method": "title_evidence_only_ridge",
        "image_embedding_used": False,
        "validation": {
            "best_r2": bundle.gap_metrics.get("best_r2"),
            "median_r2": bundle.gap_metrics.get("median_r2"),
            "targets": bundle.gap_metrics.get("targets"),
            "interval": bundle.intervals.get("convention_gap_best_target_r2"),
        },
    }


def _category_fit(
    probabilities: np.ndarray,
    bundle: RuntimeBundle,
    category: str,
) -> dict[str, Any]:
    """How much of the model's read lands on this category's measured mixture."""
    try:
        taxonomy = category_taxonomy()
        mixture: CategoryMixture = taxonomy.mixture(category)
        mass = taxonomy.fit_mass(
            probabilities,
            category,
            order=bundle.category_order,
        )
        position = fit_reference().position(mass, category)
    except TaxonomyUnavailable as exc:
        return {"available": False, "reason": str(exc)}
    sentence = None
    if mixture.supported and position is not None:
        sentence = (
            f"About {position['per_hundred_more_typical']} in 100 "
            f"{mixture.label} thumbnails we measured read as more typically "
            f"{mixture.label} than yours."
        )
    return {
        "available": mixture.supported and position is not None,
        "reason": mixture.unsupported_reason,
        "category": mixture.category,
        "label": mixture.label,
        "fit_mass": round(float(mass), 6),
        "counts": position,
        "sentence": sentence,
        "state": (
            "unknown"
            if position is None
            else ("unusual" if position["percentile"] <= 25.0 else "typical")
        ),
        "reference_rows": mixture.rows,
        "reference_channels": mixture.channels,
        "typical_official_categories": [
            {"category_id": key, "label": label, "share": round(weight, 4)}
            for key, label, weight in mixture.top(3)
        ],
        "taxonomy": taxonomy.evidence(),
    }


def _regression_direction(value: float, threshold: float) -> str:
    if value > threshold:
        return "above_baseline_signal"
    if value < -threshold:
        return "below_baseline_signal"
    return "near_baseline_signal"


def predict_experimental_model(
    measurement: RubricMeasurement,
    title: str,
    category: str | None = None,
) -> dict[str, Any]:
    """Return a fail-open research payload from measurements already in memory."""
    if measurement.semantic.image_embedding is None:
        return _unavailable(
            measurement.semantic.reason
            or "The image embedding needed by the experimental model is unavailable."
        )
    if measurement.semantic.title_embedding is None:
        return _unavailable(
            measurement.semantic.reason
            or "The title embedding needed by the experimental model is unavailable."
        )
    try:
        config = load_yaml(RUNTIME_CONFIG)
        bundle = runtime_bundle()
        auxiliary, missing = _auxiliary_vector(
            measurement,
            title,
            bundle.auxiliary_feature_names,
        )
        features = bundle.preprocessor.transform(
            np.asarray([measurement.semantic.image_embedding], dtype=np.float32),
            np.asarray([measurement.semantic.title_embedding], dtype=np.float32),
            auxiliary,
        )
        probabilities: list[np.ndarray] = []
        regressions: list[np.ndarray] = []
        for model in bundle.models:
            probability, regression = predict_multitask_model(
                model,
                features,
                batch_size=1,
                device="cpu",
            )
            probabilities.append(probability)
            regressions.append(regression)
    except (
        ExperimentalModelUnavailable,
        EOFError,
        KeyError,
        OSError,
        pickle.UnpicklingError,
        RuntimeError,
        TypeError,
        ValueError,
        yaml.YAMLError,
    ) as exc:
        return _unavailable(str(exc))

    raw_probability = np.mean(probabilities, axis=0)
    ensemble_probability = apply_temperature(
        raw_probability,
        bundle.calibration_temperature,
    )[0]
    regression_estimate = float(np.mean(regressions, axis=0)[0])
    suggestion_count = max(
        1,
        min(
            int(config["classification"]["suggestions"]),
            len(bundle.category_names),
        ),
    )
    ranked = np.argsort(ensemble_probability)[::-1][:suggestion_count]
    suggestions = [
        {
            "category_id": bundle.category_order[int(index)],
            "label": bundle.category_names[int(index)].rsplit(" [", 1)[0],
            "probability": round(float(ensemble_probability[int(index)]), 6),
        }
        for index in ranked
    ]
    threshold = float(config["regression"]["neutral_log_ratio_threshold"])
    regression_r2 = float(bundle.regression_metrics["r2"])
    minimum_r2 = float(config["regression"]["minimum_product_r2"])
    gap_settings = dict(config.get("convention_gap", {}))
    gap_payload = (
        _gap_rows(
            bundle,
            measurement,
            title,
            minimum_z=float(gap_settings.get("minimum_absolute_z", 1.0)),
            maximum_rows=int(gap_settings.get("maximum_rows", 3)),
        )
        if gap_settings.get("enabled", True)
        else {"available": False, "reason": "The convention check is disabled."}
    )
    fit_payload = (
        _category_fit(ensemble_probability, bundle, category)
        if category
        else {"available": False, "reason": "No category was supplied."}
    )
    return {
        "available": True,
        "status": "available",
        "version": bundle.version,
        "reason": None,
        "category_fit": fit_payload,
        "convention_gap": gap_payload,
        "classification": {
            "suggestions": suggestions,
            "macro_f1": float(bundle.classification_metrics["macro_f1"]),
            "balanced_accuracy": float(
                bundle.classification_metrics["balanced_accuracy"]
            ),
            "calibration_temperature": round(bundle.calibration_temperature, 4),
            "expected_calibration_error": float(
                bundle.classification_metrics["expected_calibration_error"]
            ),
            "interval": bundle.intervals.get("classification_macro_f1"),
            "caveat": str(config["copy"]["classification_caveat"]),
        },
        "regression": {
            "estimate_log_ratio": round(regression_estimate, 6),
            "direction": _regression_direction(regression_estimate, threshold),
            "decision_grade": bool(
                config["regression"]["decision_grade"] and regression_r2 >= minimum_r2
            ),
            "validation": {
                "r2": regression_r2,
                "mae": float(bundle.regression_metrics["mae"]),
                "spearman": float(bundle.regression_metrics["spearman"]),
                "pairwise_accuracy": float(
                    bundle.regression_metrics["pairwise_accuracy"]
                ),
                "interval": bundle.intervals.get("regression_r2"),
            },
            "caveat": str(config["copy"]["regression_caveat"]),
        },
        "feature_coverage": round(
            1.0 - len(missing) / len(bundle.auxiliary_feature_names),
            4,
        ),
        "missing_features": missing,
        "decision_role": "research_only",
        "rubric_affected": False,
        "artifacts": {
            "model": {
                "path": str(bundle.model_path.relative_to(resolve_project_path("."))),
                "sha256": bundle.model_sha256,
            },
            "preprocessor": {
                "path": str(
                    bundle.preprocessor_path.relative_to(resolve_project_path("."))
                ),
                "sha256": bundle.preprocessor_sha256,
            },
            "evaluation": {
                "path": str(
                    bundle.evaluation_path.relative_to(resolve_project_path("."))
                ),
                "sha256": bundle.evaluation_sha256,
            },
        },
    }


def experimental_model_status() -> dict[str, Any]:
    """Return lightweight availability without running feature extraction."""
    try:
        bundle = runtime_bundle()
    except (
        ExperimentalModelUnavailable,
        EOFError,
        KeyError,
        OSError,
        pickle.UnpicklingError,
        RuntimeError,
        TypeError,
        ValueError,
        yaml.YAMLError,
    ) as exc:
        return _unavailable(str(exc))
    return {
        "available": True,
        "status": "ready",
        "version": bundle.version,
        "reason": None,
        "decision_role": "research_only",
        "rubric_affected": False,
    }
