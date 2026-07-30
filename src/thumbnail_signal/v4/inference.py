"""Fail-closed runtime binding for released v4 inference bundles."""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
from lightgbm import Booster  # type: ignore[import-untyped]

from thumbnail_signal.v4.config import project_root, resolve_project_path, sha256_file
from thumbnail_signal.v4.context import (
    prior_performance_feature_values,
    relative_thumbnail_feature_values,
)
from thumbnail_signal.v4.labels import (
    MAX_HISTORY_UPLOADS,
    OUTPERFORM_RATIO,
    UNDERPERFORM_RATIO,
    performance_class,
    relative_lift,
)
from thumbnail_signal.v4.release import (
    output_state,
    release_artifact,
    withheld_prediction,
)

BUNDLE_SCHEMA_VERSION = "thumbnail-signal-v4-linear-v1"
ADAPTIVE_BUNDLE_SCHEMA_VERSION = "thumbnail-signal-v4-adaptive-v1"
RELEASE_ARTIFACT_PATH = "artifacts/v4/release.json"


class V4InferenceError(RuntimeError):
    """Raised when a released bundle cannot produce a trustworthy prediction."""


def _finite_vector(value: Any, *, label: str, size: int) -> np.ndarray:
    vector = np.asarray(value, dtype=np.float64)
    if vector.ndim != 1 or len(vector) != size:
        raise V4InferenceError(f"{label} must contain exactly {size} values.")
    if not np.isfinite(vector).all():
        raise V4InferenceError(f"{label} contains a non-finite value.")
    return vector


@dataclass(frozen=True)
class LinearInferenceBundle:
    """Portable StandardScaler + Ridge parameters stored as non-executable JSON."""

    model_version: str
    outputs: frozenset[str]
    feature_names: tuple[str, ...]
    fill_values: np.ndarray
    scaler_mean: np.ndarray
    scaler_scale: np.ndarray
    coefficients: np.ndarray
    intercept: float
    calibration_residuals: np.ndarray
    minimum_feature_coverage: float

    @classmethod
    def from_payload(cls, payload: Mapping[str, Any]) -> LinearInferenceBundle:
        if payload.get("schema_version") != BUNDLE_SCHEMA_VERSION:
            raise V4InferenceError("The v4 inference bundle schema is unsupported.")

        model_version = str(payload.get("model_version") or "").strip()
        if not model_version:
            raise V4InferenceError("The v4 inference bundle has no model version.")

        raw_names = payload.get("feature_names")
        if not isinstance(raw_names, list) or not raw_names:
            raise V4InferenceError("The v4 inference bundle has no feature schema.")
        feature_names = tuple(str(name) for name in raw_names)
        if any(not name for name in feature_names) or len(set(feature_names)) != len(
            feature_names
        ):
            raise V4InferenceError(
                "The v4 inference bundle feature names must be non-empty and unique."
            )

        outputs = frozenset(str(output) for output in payload.get("outputs", []))
        valid_outputs = {
            "relative_lift",
            "classification_probability",
            "performance_ranking",
        }
        if not outputs or not outputs.issubset(valid_outputs):
            raise V4InferenceError("The v4 inference bundle declares invalid outputs.")

        size = len(feature_names)
        fill_values = _finite_vector(
            payload.get("fill_values"), label="fill_values", size=size
        )
        scaler = payload.get("scaler")
        ridge = payload.get("ridge")
        if not isinstance(scaler, Mapping) or not isinstance(ridge, Mapping):
            raise V4InferenceError(
                "The v4 inference bundle is missing scaler or ridge parameters."
            )
        scaler_mean = _finite_vector(scaler.get("mean"), label="scaler.mean", size=size)
        scaler_scale = _finite_vector(
            scaler.get("scale"), label="scaler.scale", size=size
        )
        if np.any(scaler_scale <= 0):
            raise V4InferenceError("scaler.scale values must be positive.")
        coefficients = _finite_vector(
            ridge.get("coefficients"), label="ridge.coefficients", size=size
        )
        intercept_value = ridge.get("intercept")
        try:
            intercept = (
                float(intercept_value) if intercept_value is not None else math.nan
            )
        except (TypeError, ValueError) as exc:
            raise V4InferenceError("ridge.intercept must be numeric.") from exc
        if not math.isfinite(intercept):
            raise V4InferenceError("ridge.intercept must be finite.")

        residuals = np.asarray(
            payload.get("calibration_residuals", []), dtype=np.float64
        )
        if residuals.ndim != 1 or not np.isfinite(residuals).all():
            raise V4InferenceError(
                "calibration_residuals must be a finite one-dimensional array."
            )
        if "classification_probability" in outputs and residuals.size == 0:
            raise V4InferenceError(
                "Classification probability requires calibration residuals."
            )

        try:
            minimum_coverage = float(payload.get("minimum_feature_coverage", 1.0))
        except (TypeError, ValueError) as exc:
            raise V4InferenceError("minimum_feature_coverage must be numeric.") from exc
        if not 0 < minimum_coverage <= 1:
            raise V4InferenceError(
                "minimum_feature_coverage must be greater than zero and at most one."
            )

        return cls(
            model_version=model_version,
            outputs=outputs,
            feature_names=feature_names,
            fill_values=fill_values,
            scaler_mean=scaler_mean,
            scaler_scale=scaler_scale,
            coefficients=coefficients,
            intercept=intercept,
            calibration_residuals=np.sort(residuals),
            minimum_feature_coverage=minimum_coverage,
        )

    @classmethod
    def load(cls, path: Path) -> LinearInferenceBundle:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise V4InferenceError(
                "The v4 inference bundle could not be read as JSON."
            ) from exc
        if not isinstance(payload, Mapping):
            raise V4InferenceError("The v4 inference bundle must contain an object.")
        return cls.from_payload(payload)

    def predict_residual(self, features: Mapping[str, float]) -> tuple[float, float]:
        vector = self.fill_values.copy()
        present = 0
        for index, name in enumerate(self.feature_names):
            value = features.get(name)
            if value is None:
                continue
            try:
                numeric = float(value)
            except (TypeError, ValueError):
                continue
            if not math.isfinite(numeric):
                continue
            vector[index] = numeric
            present += 1

        coverage = present / len(self.feature_names)
        if coverage < self.minimum_feature_coverage:
            raise V4InferenceError(
                "The released model requires "
                f"{self.minimum_feature_coverage:.0%} feature coverage; "
                f"this request provided {coverage:.0%}."
            )
        standardized = (vector - self.scaler_mean) / self.scaler_scale
        predicted = float(np.dot(standardized, self.coefficients) + self.intercept)
        if not math.isfinite(predicted):
            raise V4InferenceError("The released model produced a non-finite value.")
        return predicted, coverage

    def probabilities(self, predicted_y: float) -> dict[str, float]:
        if self.calibration_residuals.size == 0:
            raise V4InferenceError("The released model has no calibration residuals.")

        def cdf(threshold: float) -> float:
            return float(
                np.searchsorted(self.calibration_residuals, threshold, side="right")
                / self.calibration_residuals.size
            )

        under = cdf(math.log(UNDERPERFORM_RATIO) - predicted_y)
        outperform = 1.0 - cdf(math.log(OUTPERFORM_RATIO) - predicted_y)
        neutral = max(0.0, 1.0 - under - outperform)
        total = under + neutral + outperform
        return {
            "underperform": under / total,
            "neutral": neutral / total,
            "outperform": outperform / total,
        }


@dataclass(frozen=True)
class AdaptiveInferenceBundle:
    """Verified Ridge + LightGBM blend stored as data, never as a pickle."""

    model_version: str
    outputs: frozenset[str]
    history_feature_names: tuple[str, ...]
    adaptive_feature_names: tuple[str, ...]
    history_fill_values: np.ndarray
    history_scaler_mean: np.ndarray
    history_scaler_scale: np.ndarray
    history_coefficients: np.ndarray
    history_intercept: float
    history_weight: float
    adaptive_model: Booster
    adaptive_weight: float
    calibration_residuals: np.ndarray
    minimum_feature_coverage: float
    minimum_history_coverage: float

    @classmethod
    def from_payload(cls, payload: Mapping[str, Any]) -> AdaptiveInferenceBundle:
        if payload.get("schema_version") != ADAPTIVE_BUNDLE_SCHEMA_VERSION:
            raise V4InferenceError("The adaptive v4 bundle schema is unsupported.")
        model_version = str(payload.get("model_version") or "").strip()
        if not model_version:
            raise V4InferenceError("The adaptive v4 bundle has no model version.")
        outputs = frozenset(str(output) for output in payload.get("outputs", []))
        valid_outputs = {
            "relative_lift",
            "classification_probability",
            "performance_ranking",
        }
        if not outputs or not outputs.issubset(valid_outputs):
            raise V4InferenceError("The adaptive v4 bundle declares invalid outputs.")

        history = payload.get("history_component")
        adaptive = payload.get("adaptive_component")
        if not isinstance(history, Mapping) or not isinstance(adaptive, Mapping):
            raise V4InferenceError("The adaptive v4 bundle is missing a component.")
        history_names = _validated_names(history.get("feature_names"), label="history")
        adaptive_names = _validated_names(
            adaptive.get("feature_names"), label="adaptive"
        )
        history_size = len(history_names)
        fill_values = _finite_vector(
            history.get("fill_values"),
            label="history.fill_values",
            size=history_size,
        )
        scaler = history.get("scaler")
        ridge = history.get("ridge")
        if not isinstance(scaler, Mapping) or not isinstance(ridge, Mapping):
            raise V4InferenceError("The adaptive v4 history component is incomplete.")
        scaler_mean = _finite_vector(
            scaler.get("mean"), label="history.scaler.mean", size=history_size
        )
        scaler_scale = _finite_vector(
            scaler.get("scale"), label="history.scaler.scale", size=history_size
        )
        if np.any(scaler_scale <= 0):
            raise V4InferenceError(
                "The adaptive v4 history scaler has a non-positive scale."
            )
        coefficients = _finite_vector(
            ridge.get("coefficients"),
            label="history.ridge.coefficients",
            size=history_size,
        )
        history_intercept = _finite_number(
            ridge.get("intercept"), label="history.ridge.intercept"
        )
        history_weight = _finite_number(history.get("weight"), label="history.weight")
        adaptive_weight = _finite_number(
            adaptive.get("weight"), label="adaptive.weight"
        )
        if (
            history_weight < 0
            or adaptive_weight < 0
            or not math.isclose(history_weight + adaptive_weight, 1.0)
        ):
            raise V4InferenceError("The adaptive v4 component weights must sum to one.")
        model_text = adaptive.get("lightgbm_model")
        if not isinstance(model_text, str) or not model_text.strip():
            raise V4InferenceError("The adaptive v4 bundle has no LightGBM model data.")
        try:
            adaptive_model = Booster(model_str=model_text)
        except Exception as exc:
            raise V4InferenceError(
                "The adaptive v4 LightGBM model data is invalid."
            ) from exc
        if adaptive_model.num_feature() != len(adaptive_names):
            raise V4InferenceError(
                "The adaptive v4 model and feature schema do not align."
            )

        residuals = np.asarray(
            payload.get("calibration_residuals", []), dtype=np.float64
        )
        if residuals.ndim != 1 or not np.isfinite(residuals).all():
            raise V4InferenceError(
                "calibration_residuals must be a finite one-dimensional array."
            )
        if "classification_probability" in outputs and residuals.size == 0:
            raise V4InferenceError(
                "Classification probability requires calibration residuals."
            )
        minimum_coverage = _coverage_value(
            payload.get("minimum_feature_coverage", 1.0),
            label="minimum_feature_coverage",
        )
        minimum_history = _coverage_value(
            payload.get("minimum_history_coverage", 1.0),
            label="minimum_history_coverage",
        )
        return cls(
            model_version=model_version,
            outputs=outputs,
            history_feature_names=history_names,
            adaptive_feature_names=adaptive_names,
            history_fill_values=fill_values,
            history_scaler_mean=scaler_mean,
            history_scaler_scale=scaler_scale,
            history_coefficients=coefficients,
            history_intercept=history_intercept,
            history_weight=history_weight,
            adaptive_model=adaptive_model,
            adaptive_weight=adaptive_weight,
            calibration_residuals=np.sort(residuals),
            minimum_feature_coverage=minimum_coverage,
            minimum_history_coverage=minimum_history,
        )

    def predict_residual(self, features: Mapping[str, float]) -> tuple[float, float]:
        history = self.history_fill_values.copy()
        history_present = 0
        for index, name in enumerate(self.history_feature_names):
            numeric = _feature_number(features.get(name))
            if numeric is not None:
                history[index] = numeric
                history_present += 1
        history_coverage = history_present / len(self.history_feature_names)
        if history_coverage < self.minimum_history_coverage:
            raise V4InferenceError(
                "The released model requires "
                f"{self.minimum_history_coverage:.0%} history coverage; "
                f"this request provided {history_coverage:.0%}."
            )

        adaptive = np.full(len(self.adaptive_feature_names), np.nan, dtype=np.float64)
        adaptive_present = 0
        for index, name in enumerate(self.adaptive_feature_names):
            numeric = _feature_number(features.get(name))
            if numeric is not None:
                adaptive[index] = numeric
                adaptive_present += 1
        required_names = set(self.history_feature_names) | set(
            self.adaptive_feature_names
        )
        present_names = sum(
            _feature_number(features.get(name)) is not None for name in required_names
        )
        coverage = present_names / len(required_names)
        if coverage < self.minimum_feature_coverage:
            raise V4InferenceError(
                "The released model requires "
                f"{self.minimum_feature_coverage:.0%} feature coverage; "
                f"this request provided {coverage:.0%}."
            )
        if adaptive_present == 0:
            raise V4InferenceError("The adaptive v4 feature block is unavailable.")

        standardized = (history - self.history_scaler_mean) / self.history_scaler_scale
        history_prediction = float(
            np.dot(standardized, self.history_coefficients) + self.history_intercept
        )
        adaptive_prediction = float(
            self.adaptive_model.predict(adaptive.reshape(1, -1))[0]
        )
        predicted = (
            self.history_weight * history_prediction
            + self.adaptive_weight * adaptive_prediction
        )
        if not math.isfinite(predicted):
            raise V4InferenceError("The released model produced a non-finite value.")
        return predicted, coverage

    def probabilities(self, predicted_y: float) -> dict[str, float]:
        return _residual_probabilities(self.calibration_residuals, predicted_y)


def _validated_names(value: Any, *, label: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not value:
        raise V4InferenceError(f"The {label} feature schema is missing.")
    names = tuple(str(name) for name in value)
    if any(not name for name in names) or len(set(names)) != len(names):
        raise V4InferenceError(
            f"The {label} feature names must be non-empty and unique."
        )
    return names


def _finite_number(value: Any, *, label: str) -> float:
    try:
        numeric = float(value)
    except (TypeError, ValueError) as exc:
        raise V4InferenceError(f"{label} must be numeric.") from exc
    if not math.isfinite(numeric):
        raise V4InferenceError(f"{label} must be finite.")
    return numeric


def _coverage_value(value: Any, *, label: str) -> float:
    numeric = _finite_number(value, label=label)
    if not 0 < numeric <= 1:
        raise V4InferenceError(f"{label} must be greater than zero and at most one.")
    return numeric


def _feature_number(value: Any) -> float | None:
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    return numeric if math.isfinite(numeric) else None


def _residual_probabilities(
    residuals: np.ndarray, predicted_y: float
) -> dict[str, float]:
    if residuals.size == 0:
        raise V4InferenceError("The released model has no calibration residuals.")

    def cdf(threshold: float) -> float:
        return float(
            np.searchsorted(residuals, threshold, side="right") / residuals.size
        )

    under = cdf(math.log(UNDERPERFORM_RATIO) - predicted_y)
    outperform = 1.0 - cdf(math.log(OUTPERFORM_RATIO) - predicted_y)
    neutral = max(0.0, 1.0 - under - outperform)
    total = under + neutral + outperform
    return {
        "underperform": under / total,
        "neutral": neutral / total,
        "outperform": outperform / total,
    }


def _safe_bundle_path(value: str) -> Path:
    root = project_root()
    path = resolve_project_path(value).resolve()
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise V4InferenceError(
            "The v4 inference bundle must be inside the project root."
        ) from exc
    return path


@lru_cache(maxsize=4)
def _load_verified_bundle(
    path_value: str, expected_sha256: str, expected_schema: str
) -> LinearInferenceBundle | AdaptiveInferenceBundle:
    path = _safe_bundle_path(path_value)
    if not path.is_file():
        raise V4InferenceError("The published v4 inference bundle is missing.")
    if len(expected_sha256) != 64 or sha256_file(path) != expected_sha256:
        raise V4InferenceError(
            "The published v4 inference bundle checksum does not match."
        )
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise V4InferenceError(
            "The v4 inference bundle could not be read as JSON."
        ) from exc
    if not isinstance(payload, Mapping):
        raise V4InferenceError("The v4 inference bundle must contain an object.")
    if payload.get("schema_version") != expected_schema:
        raise V4InferenceError(
            "The v4 inference bundle schema does not match its descriptor."
        )
    if expected_schema == BUNDLE_SCHEMA_VERSION:
        return LinearInferenceBundle.from_payload(payload)
    if expected_schema == ADAPTIVE_BUNDLE_SCHEMA_VERSION:
        return AdaptiveInferenceBundle.from_payload(payload)
    raise V4InferenceError(
        "The published v4 inference bundle descriptor has an unsupported schema."
    )


def released_bundle() -> LinearInferenceBundle | AdaptiveInferenceBundle:
    descriptor = release_artifact().get("inference_bundle")
    if not isinstance(descriptor, Mapping) or not descriptor.get("published"):
        raise V4InferenceError("A versioned v4 inference bundle is not published.")
    artifact_path = str(descriptor.get("artifact") or "").strip()
    expected_sha256 = str(descriptor.get("sha256") or "").strip().lower()
    expected_schema = str(descriptor.get("schema_version") or "").strip()
    expected_model = str(descriptor.get("model_version") or "").strip()
    if not artifact_path or not expected_sha256 or not expected_model:
        raise V4InferenceError(
            "The published v4 inference bundle descriptor is incomplete."
        )
    if expected_schema not in {
        BUNDLE_SCHEMA_VERSION,
        ADAPTIVE_BUNDLE_SCHEMA_VERSION,
    }:
        raise V4InferenceError(
            "The published v4 inference bundle descriptor has an unsupported schema."
        )
    bundle = _load_verified_bundle(artifact_path, expected_sha256, expected_schema)
    if bundle.model_version != expected_model:
        raise V4InferenceError(
            "The v4 inference bundle model version does not match its descriptor."
        )
    return bundle


def _add_finite(features: dict[str, float], name: str, value: Any) -> None:
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return
    if math.isfinite(numeric):
        features[name] = numeric


def candidate_feature_values(
    *,
    raw_values: Mapping[str, Any],
    rubric: Mapping[str, Any],
    image_embedding: Sequence[float] | np.ndarray | None = None,
    title_embedding: Sequence[float] | np.ndarray | None = None,
    context: Mapping[str, Any] | None = None,
    prior_performance_values: Sequence[float] | None = None,
    raw_reference_values: Mapping[str, Sequence[float]] | None = None,
) -> dict[str, float]:
    """Create the stable live-feature namespace consumed by released bundles."""
    features: dict[str, float] = {}
    for name, value in raw_values.items():
        _add_finite(features, f"raw.{name}", value)

    _add_finite(features, "rubric.overall", rubric.get("score"))
    for criterion in rubric.get("criteria", []):
        if isinstance(criterion, Mapping):
            key = str(criterion.get("key") or "").strip()
            if key:
                _add_finite(features, f"rubric.{key}", criterion.get("score"))

    image = (
        np.asarray(image_embedding, dtype=np.float64).reshape(-1)
        if image_embedding is not None
        else np.asarray([], dtype=np.float64)
    )
    title = (
        np.asarray(title_embedding, dtype=np.float64).reshape(-1)
        if title_embedding is not None
        else np.asarray([], dtype=np.float64)
    )
    for index, value in enumerate(image):
        _add_finite(features, f"image_embedding.{index}", value)
    for index, value in enumerate(title):
        _add_finite(features, f"title_embedding.{index}", value)
    if image.size and image.shape == title.shape:
        for index, value in enumerate(image * title):
            _add_finite(features, f"title_image_interaction.{index}", value)

    context_values = context or {}
    for name, value in context_values.items():
        _add_finite(features, f"context.{name}", value)

    age_days = context_values.get("age_days")
    expected_views = context_values.get("expected_baseline_views")
    prior_uploads = context_values.get("prior_uploads")
    duration_seconds = context_values.get("duration_seconds")
    if age_days is not None:
        try:
            age = max(float(age_days), 0.0)
        except (TypeError, ValueError):
            pass
        else:
            _add_finite(features, "history.log_age_days", math.log1p(age))
    if expected_views is not None:
        try:
            baseline = max(float(expected_views), 0.0)
        except (TypeError, ValueError):
            pass
        else:
            _add_finite(
                features,
                "history.log_expected_baseline_views",
                math.log1p(baseline),
            )
    if prior_uploads is not None:
        try:
            history_count = max(float(prior_uploads), 0.0)
        except (TypeError, ValueError):
            pass
        else:
            _add_finite(
                features,
                "history.prior_upload_fraction",
                min(history_count, float(MAX_HISTORY_UPLOADS))
                / float(MAX_HISTORY_UPLOADS),
            )
    if duration_seconds is not None:
        try:
            duration = max(float(duration_seconds), 0.0)
        except (TypeError, ValueError):
            pass
        else:
            _add_finite(features, "duration.log_seconds", math.log1p(duration))

    for name in ("niche", "category"):
        value = str(context_values.get(name) or "").strip().lower()
        if value:
            features[f"{name}.{value}"] = 1.0

    if prior_performance_values is not None:
        features.update(prior_performance_feature_values(prior_performance_values))
    if raw_reference_values:
        features.update(
            relative_thumbnail_feature_values(
                raw_values,
                raw_reference_values,
                tuple(raw_reference_values),
            )
        )
    return features


def _runtime_failure(output: str, exc: V4InferenceError) -> dict[str, Any]:
    return withheld_prediction(
        output,
        f"The released v4 model could not be verified for this request. {exc}",
    )


def candidate_prediction(
    features: Mapping[str, float],
    *,
    prediction_horizon_days: float | None = None,
) -> dict[str, Any]:
    """Predict a candidate only when its output gates and bundle both verify."""
    lift_state = output_state("relative_lift")
    probability_state = output_state("classification_probability")
    lift_available = bool(lift_state["available"])
    probability_available = bool(probability_state["available"])
    if not lift_available and not probability_available:
        return lift_state

    output = "classification_probability" if probability_available else "relative_lift"
    try:
        bundle = released_bundle()
        required_outputs = {
            name
            for name, available in (
                ("relative_lift", lift_available),
                ("classification_probability", probability_available),
            )
            if available
        }
        if not required_outputs.issubset(bundle.outputs):
            raise V4InferenceError(
                "The bundle does not implement every released candidate output."
            )
        predicted_y, coverage = bundle.predict_residual(features)
        prediction: dict[str, Any] = {
            "available": True,
            "output": output,
            "release_artifact": RELEASE_ARTIFACT_PATH,
            "model_version": bundle.model_version,
            "feature_coverage": round(coverage, 4),
        }
        if prediction_horizon_days is not None:
            prediction["prediction_horizon_days"] = float(prediction_horizon_days)
        if lift_available:
            prediction["relative_lift"] = float(relative_lift(predicted_y))
        if probability_available:
            prediction["predicted_class"] = performance_class(predicted_y)
            prediction["probabilities"] = bundle.probabilities(predicted_y)
        return prediction
    except V4InferenceError as exc:
        return _runtime_failure(output, exc)


def ranking_prediction(
    candidates: Sequence[Mapping[str, float]],
) -> dict[str, Any]:
    """Rank candidates with one released residual model under shared context."""
    state = output_state("performance_ranking")
    if not state["available"]:
        return state
    try:
        bundle = released_bundle()
        if "performance_ranking" not in bundle.outputs:
            raise V4InferenceError(
                "The bundle does not implement released performance ranking."
            )
        rows = [
            (*bundle.predict_residual(features), index + 1)
            for index, features in enumerate(candidates)
        ]
        residuals = [row[0] for row in rows]
        if len(residuals) > 1 and np.ptp(residuals) <= 1e-12:
            raise V4InferenceError(
                "The released model does not distinguish these candidates."
            )
        ordering = sorted(rows, key=lambda row: (-row[0], row[2]))
        return {
            "available": True,
            "output": "performance_ranking",
            "release_artifact": RELEASE_ARTIFACT_PATH,
            "model_version": bundle.model_version,
            "feature_coverage": round(min(row[1] for row in rows), 4),
            "ordering": [
                {
                    "candidate": candidate,
                    "predicted_residual": float(predicted),
                    "rank": rank,
                }
                for rank, (predicted, _coverage, candidate) in enumerate(
                    ordering, start=1
                )
            ],
        }
    except V4InferenceError as exc:
        return _runtime_failure("performance_ranking", exc)


def prediction_capability(output: str = "relative_lift") -> dict[str, Any]:
    """Report a usable released runtime without inventing a candidate value."""
    state = output_state(output)
    if not state["available"]:
        return state
    try:
        bundle = released_bundle()
        if output not in bundle.outputs:
            raise V4InferenceError(
                f"The bundle does not implement released output {output}."
            )
        return {
            "available": True,
            "output": output,
            "release_artifact": RELEASE_ARTIFACT_PATH,
            "model_version": bundle.model_version,
        }
    except V4InferenceError as exc:
        return _runtime_failure(output, exc)
