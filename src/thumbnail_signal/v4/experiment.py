"""Reusable regression experiment primitives for the v4 ablation runner."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
from lightgbm import LGBMRegressor  # type: ignore[import-untyped]
from sklearn.impute import SimpleImputer  # type: ignore[import-untyped]
from sklearn.linear_model import Ridge  # type: ignore[import-untyped]
from sklearn.pipeline import make_pipeline  # type: ignore[import-untyped]
from sklearn.preprocessing import StandardScaler  # type: ignore[import-untyped]

from thumbnail_signal.v4.evaluation import (
    Fold,
    ResidualDistributionCalibrator,
    bootstrap_pairwise_interval,
    multiclass_brier,
    multiclass_ece,
    paired_bootstrap_mae_improvement,
    paired_bootstrap_pairwise_improvement,
    pairwise_accuracy,
)
from thumbnail_signal.v4.labels import performance_class


@dataclass
class OutOfFoldRegression:
    prediction: np.ndarray
    evaluated: np.ndarray
    fold_mae: list[float]
    fold_rows: list[int]


@dataclass
class AdaptiveRegressionModel:
    """Fitted low-capacity history model plus robust context model."""

    history_imputer: SimpleImputer
    history_scaler: StandardScaler
    history_ridge: Ridge
    adaptive_estimator: LGBMRegressor
    history_weight: float
    adaptive_weight: float

    def predict(
        self,
        history_features: np.ndarray,
        adaptive_features: np.ndarray,
    ) -> np.ndarray:
        history = self.history_imputer.transform(history_features)
        history = self.history_scaler.transform(history)
        history_prediction = np.asarray(
            self.history_ridge.predict(history), dtype=np.float64
        )
        adaptive_prediction = np.asarray(
            self.adaptive_estimator.predict(_nan_matrix(adaptive_features)),
            dtype=np.float64,
        )
        return (
            self.history_weight * history_prediction
            + self.adaptive_weight * adaptive_prediction
        )


def _finite_matrix(matrix: np.ndarray) -> np.ndarray:
    values = np.asarray(matrix, dtype=np.float64)
    if values.ndim != 2:
        raise ValueError("Ablation features must be a two-dimensional matrix.")
    result = values.copy()
    for column in range(result.shape[1]):
        finite = np.isfinite(result[:, column])
        fill = float(np.median(result[finite, column])) if finite.any() else 0.0
        result[~finite, column] = fill
    return result


def _nan_matrix(matrix: np.ndarray) -> np.ndarray:
    """Keep native missing values while rejecting infinities."""
    values = np.asarray(matrix, dtype=np.float64).copy()
    if values.ndim != 2:
        raise ValueError("Adaptive features must be a two-dimensional matrix.")
    values[np.isinf(values)] = np.nan
    return values


def fit_adaptive_regression(
    history_features: np.ndarray,
    adaptive_features: np.ndarray,
    target: Sequence[float],
    settings: Mapping[str, Any],
) -> AdaptiveRegressionModel:
    """Fit the fixed v4.1 history/context ensemble."""
    history = np.asarray(history_features, dtype=np.float64)
    adaptive = _nan_matrix(adaptive_features)
    y = np.asarray(target, dtype=np.float64)
    if history.ndim != 2 or len(history) != len(adaptive) or len(history) != len(y):
        raise ValueError("Adaptive model inputs must be aligned two-dimensional rows.")

    history_settings = settings.get("history_estimator", {})
    adaptive_settings = settings.get("adaptive_estimator", {})
    if not isinstance(history_settings, Mapping) or not isinstance(
        adaptive_settings, Mapping
    ):
        raise TypeError("Adaptive model settings are incomplete.")
    history_weight = float(history_settings.get("weight", 0.0))
    adaptive_weight = float(adaptive_settings.get("weight", 0.0))
    if (
        history_weight < 0
        or adaptive_weight < 0
        or not math.isclose(history_weight + adaptive_weight, 1.0)
    ):
        raise ValueError("Adaptive ensemble weights must be non-negative and sum to 1.")

    imputer = SimpleImputer(strategy="median")
    scaler = StandardScaler()
    imputed_history = imputer.fit_transform(history)
    scaled_history = scaler.fit_transform(imputed_history)
    ridge = Ridge(alpha=float(history_settings.get("alpha", 1000.0)))
    ridge.fit(scaled_history, y)

    allowed_tree_parameters = {
        "objective",
        "n_estimators",
        "learning_rate",
        "max_depth",
        "num_leaves",
        "min_child_samples",
        "reg_lambda",
        "reg_alpha",
        "colsample_bytree",
        "random_state",
    }
    tree_parameters = {
        key: value
        for key, value in adaptive_settings.items()
        if key in allowed_tree_parameters
    }
    tree = LGBMRegressor(
        **tree_parameters,
        deterministic=True,
        force_col_wise=True,
        n_jobs=-1,
        verbosity=-1,
    )
    tree.fit(adaptive, y)
    return AdaptiveRegressionModel(
        history_imputer=imputer,
        history_scaler=scaler,
        history_ridge=ridge,
        adaptive_estimator=tree,
        history_weight=history_weight,
        adaptive_weight=adaptive_weight,
    )


def out_of_fold_adaptive_regression(
    history_features: np.ndarray,
    adaptive_features: np.ndarray,
    target: Sequence[float],
    folds: Sequence[Fold],
    settings: Mapping[str, Any],
) -> OutOfFoldRegression:
    """Evaluate the fixed adaptive ensemble on declared outer folds."""
    history = np.asarray(history_features, dtype=np.float64)
    adaptive = _nan_matrix(adaptive_features)
    y = np.asarray(target, dtype=np.float64)
    if len(history) != len(adaptive) or len(history) != len(y):
        raise ValueError("Adaptive model inputs must align.")
    prediction = np.full(len(y), np.nan, dtype=np.float64)
    evaluated = np.zeros(len(y), dtype=bool)
    fold_mae: list[float] = []
    fold_rows: list[int] = []
    for fold in folds:
        train = np.asarray(fold.train, dtype=int)
        test = np.asarray(fold.test, dtype=int)
        if np.intersect1d(train, test).size:
            raise ValueError("Train and test rows overlap within a fold.")
        model = fit_adaptive_regression(
            history[train],
            adaptive[train],
            y[train],
            settings,
        )
        fold_prediction = model.predict(history[test], adaptive[test])
        if evaluated[test].any():
            raise ValueError("A row appears in more than one test fold.")
        prediction[test] = fold_prediction
        evaluated[test] = True
        fold_mae.append(float(np.mean(np.abs(y[test] - fold_prediction))))
        fold_rows.append(len(test))
    if not evaluated.any():
        raise ValueError("No rows were evaluated.")
    return OutOfFoldRegression(prediction, evaluated, fold_mae, fold_rows)


def out_of_fold_ridge(
    features: np.ndarray,
    target: Sequence[float],
    folds: Sequence[Fold],
    *,
    alpha: float = 10.0,
) -> OutOfFoldRegression:
    """Fit a fixed low-capacity regressor on declared folds."""
    if alpha <= 0:
        raise ValueError("Ridge alpha must be positive.")
    matrix = _finite_matrix(features)
    y = np.asarray(target, dtype=np.float64)
    if len(matrix) != len(y):
        raise ValueError("Feature and target rows must align.")
    prediction = np.full(len(y), np.nan, dtype=np.float64)
    evaluated = np.zeros(len(y), dtype=bool)
    fold_mae: list[float] = []
    fold_rows: list[int] = []
    for fold in folds:
        train = np.asarray(fold.train, dtype=int)
        test = np.asarray(fold.test, dtype=int)
        if np.intersect1d(train, test).size:
            raise ValueError("Train and test rows overlap within a fold.")
        estimator = make_pipeline(
            StandardScaler(),
            Ridge(alpha=alpha),
        )
        estimator.fit(matrix[train], y[train])
        fold_prediction = np.asarray(estimator.predict(matrix[test]), dtype=np.float64)
        if evaluated[test].any():
            raise ValueError("A row appears in more than one test fold.")
        prediction[test] = fold_prediction
        evaluated[test] = True
        fold_mae.append(float(np.mean(np.abs(y[test] - fold_prediction))))
        fold_rows.append(len(test))
    if not evaluated.any():
        raise ValueError("No rows were evaluated.")
    return OutOfFoldRegression(prediction, evaluated, fold_mae, fold_rows)


def cross_calibrated_probabilities(
    target: Sequence[float],
    prediction: Sequence[float],
    folds: Sequence[Fold],
    *,
    chronological: bool = False,
) -> list[dict[str, float] | None]:
    """Calibrate each test fold from other out-of-fold residuals."""
    y = np.asarray(target, dtype=np.float64)
    predicted = np.asarray(prediction, dtype=np.float64)
    finite = np.isfinite(predicted)
    result: list[dict[str, float] | None] = [None] * len(y)
    prior_test: list[int] = []
    for fold in folds:
        test = np.asarray(fold.test, dtype=int)
        if chronological:
            calibration_mask = np.zeros(len(y), dtype=bool)
            calibration_mask[prior_test] = True
            calibration_mask &= finite
        else:
            calibration_mask = finite.copy()
            calibration_mask[test] = False
        if not calibration_mask.any():
            prior_test.extend(map(int, test))
            continue
        calibrator = ResidualDistributionCalibrator().fit(
            y[calibration_mask].tolist(),
            predicted[calibration_mask].tolist(),
        )
        for index in test:
            if finite[index]:
                result[index] = calibrator.probabilities(float(predicted[index]))
        prior_test.extend(map(int, test))
    return result


def evaluate_against_baseline(
    *,
    target: Sequence[float],
    groups: Sequence[str],
    baseline: OutOfFoldRegression,
    candidate: OutOfFoldRegression,
    folds: Sequence[Fold],
    bootstrap_resamples: int = 2000,
    seed: int = 20260726,
    chronological_calibration: bool = False,
) -> dict[str, Any]:
    """Evaluate regression, ranking, and calibration on identical rows."""
    y = np.asarray(target, dtype=np.float64)
    group_values = np.asarray(groups)
    mask = (
        baseline.evaluated
        & candidate.evaluated
        & np.isfinite(baseline.prediction)
        & np.isfinite(candidate.prediction)
    )
    if not mask.any():
        raise ValueError("Baseline and candidate have no shared evaluation rows.")

    y_eval = y[mask]
    groups_eval = group_values[mask]
    baseline_eval = baseline.prediction[mask]
    candidate_eval = candidate.prediction[mask]
    mae = paired_bootstrap_mae_improvement(
        y_eval,
        baseline_eval,
        candidate_eval,
        resamples=bootstrap_resamples,
        seed=seed,
    )
    baseline_pairwise, baseline_pairs = pairwise_accuracy(
        y_eval, baseline_eval, groups_eval
    )
    candidate_pairwise, candidate_pairs = pairwise_accuracy(
        y_eval, candidate_eval, groups_eval
    )
    candidate_interval = bootstrap_pairwise_interval(
        y_eval,
        candidate_eval,
        groups_eval,
        resamples=bootstrap_resamples,
        seed=seed,
    )
    pairwise_delta = paired_bootstrap_pairwise_improvement(
        y_eval,
        baseline_eval,
        candidate_eval,
        groups_eval,
        resamples=bootstrap_resamples,
        seed=seed,
    )

    # Cross-calibration operates in the original row coordinate space. Filter
    # the resulting probabilities to the exact paired evaluation rows.
    baseline_probabilities = cross_calibrated_probabilities(
        y.tolist(),
        baseline.prediction.tolist(),
        folds,
        chronological=chronological_calibration,
    )
    candidate_probabilities = cross_calibrated_probabilities(
        y.tolist(),
        candidate.prediction.tolist(),
        folds,
        chronological=chronological_calibration,
    )
    indices = np.flatnonzero(mask)
    baseline_rows = [baseline_probabilities[index] for index in indices]
    candidate_rows = [candidate_probabilities[index] for index in indices]
    calibrated = [
        index
        for index, (baseline_row, candidate_row) in enumerate(
            zip(baseline_rows, candidate_rows)
        )
        if baseline_row is not None and candidate_row is not None
    ]
    if not calibrated:
        raise ValueError("No evaluation row has leakage-safe calibration context.")
    typed_baseline = [baseline_rows[index] for index in calibrated]
    typed_candidate = [candidate_rows[index] for index in calibrated]
    labels = [performance_class(y_eval[index]) for index in calibrated]
    assert all(row is not None for row in typed_baseline)
    assert all(row is not None for row in typed_candidate)
    baseline_values = [row for row in typed_baseline if row is not None]
    candidate_values = [row for row in typed_candidate if row is not None]
    baseline_brier = multiclass_brier(baseline_values, labels)
    candidate_brier = multiclass_brier(candidate_values, labels)
    candidate_ece = multiclass_ece(candidate_values, labels)

    return {
        "rows": int(mask.sum()),
        "channels": len(np.unique(groups_eval)),
        "regression": mae,
        "ranking": {
            "baseline_pairwise_accuracy": baseline_pairwise,
            "candidate_pairwise_accuracy": candidate_pairwise,
            "baseline_pairs": baseline_pairs,
            "candidate_pairs": candidate_pairs,
            "candidate_ci95": list(candidate_interval),
            "improvement": pairwise_delta,
        },
        "calibration": {
            "rows": len(calibrated),
            "baseline_brier": baseline_brier,
            "candidate_brier": candidate_brier,
            "candidate_ece": candidate_ece,
        },
        "candidate_prediction_summary": {
            "mean": float(np.mean(candidate_eval)),
            "standard_deviation": float(np.std(candidate_eval)),
            "minimum": float(np.min(candidate_eval)),
            "maximum": float(np.max(candidate_eval)),
        },
    }


def matrix_hash(matrix: np.ndarray) -> str:
    """Compact deterministic fingerprint used in ablation provenance."""
    import hashlib

    values = np.ascontiguousarray(matrix, dtype=np.float32)
    digest = hashlib.sha256()
    digest.update(str(values.shape).encode())
    digest.update(values.tobytes())
    return digest.hexdigest()


def regression_lift(predicted_y: float) -> float:
    return math.exp(float(predicted_y)) - 1.0


def ablation_fold_mae(
    results: Mapping[str, OutOfFoldRegression],
) -> dict[str, list[float]]:
    return {name: list(result.fold_mae) for name, result in results.items()}
