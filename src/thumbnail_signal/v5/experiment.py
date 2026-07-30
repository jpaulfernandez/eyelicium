"""Leakage-safe experiment helpers for the V5 cold-start evaluation."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np
from lightgbm import LGBMRegressor  # type: ignore[import-untyped]
from sklearn.impute import SimpleImputer  # type: ignore[import-untyped]
from sklearn.linear_model import Ridge  # type: ignore[import-untyped]
from sklearn.metrics import (  # type: ignore[import-untyped]
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
)
from sklearn.pipeline import make_pipeline  # type: ignore[import-untyped]
from sklearn.preprocessing import StandardScaler  # type: ignore[import-untyped]

from thumbnail_signal.v4.evaluation import (
    Fold,
    ResidualDistributionCalibrator,
    multiclass_brier,
    multiclass_ece,
)
from thumbnail_signal.v4.experiment import OutOfFoldRegression
from thumbnail_signal.v4.labels import performance_class

CLASS_ORDER = ("underperform", "neutral", "outperform")


def _arrays(
    target: Sequence[float],
    categories: Sequence[str] | None = None,
) -> tuple[np.ndarray, np.ndarray | None]:
    y = np.asarray(target, dtype=np.float64)
    if y.ndim != 1 or not np.isfinite(y).all():
        raise ValueError("The V5 target must be a finite one-dimensional array.")
    if categories is None:
        return y, None
    category_values = np.asarray(categories).astype(str)
    if len(category_values) != len(y):
        raise ValueError("Categories and targets must align.")
    return y, category_values


def out_of_fold_statistic(
    target: Sequence[float],
    folds: Sequence[Fold],
    *,
    statistic: str = "median",
) -> OutOfFoldRegression:
    """Predict each outer test fold from a statistic fitted on training rows."""
    y, _categories = _arrays(target)
    prediction = np.full(len(y), np.nan, dtype=np.float64)
    evaluated = np.zeros(len(y), dtype=bool)
    fold_mae: list[float] = []
    fold_rows: list[int] = []
    for fold in folds:
        train = np.asarray(fold.train, dtype=int)
        test = np.asarray(fold.test, dtype=int)
        if np.intersect1d(train, test).size:
            raise ValueError("Train and test rows overlap within a fold.")
        value = (
            float(np.median(y[train]))
            if statistic == "median"
            else float(np.mean(y[train]))
            if statistic == "mean"
            else None
        )
        if value is None:
            raise ValueError("The statistic must be mean or median.")
        prediction[test] = value
        evaluated[test] = True
        fold_mae.append(float(np.mean(np.abs(y[test] - value))))
        fold_rows.append(len(test))
    if not evaluated.any():
        raise ValueError("No rows were evaluated.")
    return OutOfFoldRegression(prediction, evaluated, fold_mae, fold_rows)


def out_of_fold_category_median(
    target: Sequence[float],
    categories: Sequence[str],
    folds: Sequence[Fold],
    *,
    minimum_rows: int,
) -> OutOfFoldRegression:
    """Fit category medians inside each training fold with general shrinkage."""
    if minimum_rows < 1:
        raise ValueError("minimum_rows must be positive.")
    y, category_values = _arrays(target, categories)
    assert category_values is not None
    prediction = np.full(len(y), np.nan, dtype=np.float64)
    evaluated = np.zeros(len(y), dtype=bool)
    fold_mae: list[float] = []
    fold_rows: list[int] = []
    for fold in folds:
        train = np.asarray(fold.train, dtype=int)
        test = np.asarray(fold.test, dtype=int)
        if np.intersect1d(train, test).size:
            raise ValueError("Train and test rows overlap within a fold.")
        general = float(np.median(y[train]))
        medians: dict[str, float] = {}
        for category in np.unique(category_values[train]):
            rows = train[category_values[train] == category]
            if len(rows) >= minimum_rows:
                medians[str(category)] = float(np.median(y[rows]))
        fold_prediction = np.asarray(
            [medians.get(str(category_values[index]), general) for index in test],
            dtype=np.float64,
        )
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
    alpha: float,
) -> OutOfFoldRegression:
    """Fit imputation and scaling inside each outer training fold."""
    if alpha <= 0:
        raise ValueError("Ridge alpha must be positive.")
    matrix = np.asarray(features, dtype=np.float64).copy()
    if matrix.ndim != 2:
        raise ValueError("Ridge features must be two-dimensional.")
    matrix[np.isinf(matrix)] = np.nan
    y, _categories = _arrays(target)
    if len(matrix) != len(y):
        raise ValueError("Features and targets must align.")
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
            SimpleImputer(strategy="median", keep_empty_features=True),
            StandardScaler(),
            Ridge(alpha=alpha),
        )
        estimator.fit(matrix[train], y[train])
        fold_prediction = np.asarray(estimator.predict(matrix[test]), dtype=np.float64)
        prediction[test] = fold_prediction
        evaluated[test] = True
        fold_mae.append(float(np.mean(np.abs(y[test] - fold_prediction))))
        fold_rows.append(len(test))
    if not evaluated.any():
        raise ValueError("No rows were evaluated.")
    return OutOfFoldRegression(prediction, evaluated, fold_mae, fold_rows)


def category_interaction_matrix(
    measurements: np.ndarray,
    categories: Sequence[str],
    *,
    category_order: Sequence[str] | None = None,
) -> tuple[np.ndarray, tuple[str, ...]]:
    """Append one-hot categories and category-by-measurement interactions."""
    values = np.asarray(measurements, dtype=np.float64)
    category_values = np.asarray(categories).astype(str)
    if values.ndim != 2 or len(values) != len(category_values):
        raise ValueError("Measurements and category rows must align.")
    order = tuple(category_order or sorted(set(category_values.tolist())))
    if len(set(order)) != len(order):
        raise ValueError("category_order must contain unique values.")
    unknown = sorted(set(category_values.tolist()) - set(order))
    if unknown:
        raise ValueError(f"category_order is missing: {', '.join(unknown)}")
    one_hot = np.zeros((len(values), len(order)), dtype=np.float64)
    positions = {category: index for index, category in enumerate(order)}
    for row, category in enumerate(category_values):
        one_hot[row, positions[str(category)]] = 1.0
    interactions = np.concatenate(
        [values * one_hot[:, index : index + 1] for index in range(len(order))],
        axis=1,
    )
    return np.concatenate([values, one_hot, interactions], axis=1), order


def out_of_fold_lightgbm(
    features: np.ndarray,
    target: Sequence[float],
    folds: Sequence[Fold],
    settings: Mapping[str, Any],
) -> OutOfFoldRegression:
    """Fit the fixed constrained V5 LightGBM candidate on declared folds."""
    matrix = np.asarray(features, dtype=np.float64).copy()
    if matrix.ndim != 2:
        raise ValueError("LightGBM features must be two-dimensional.")
    matrix[np.isinf(matrix)] = np.nan
    y, _categories = _arrays(target)
    if len(matrix) != len(y):
        raise ValueError("Features and targets must align.")
    allowed = {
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
    parameters = {key: value for key, value in settings.items() if key in allowed}
    prediction = np.full(len(y), np.nan, dtype=np.float64)
    evaluated = np.zeros(len(y), dtype=bool)
    fold_mae: list[float] = []
    fold_rows: list[int] = []
    for fold in folds:
        train = np.asarray(fold.train, dtype=int)
        test = np.asarray(fold.test, dtype=int)
        if np.intersect1d(train, test).size:
            raise ValueError("Train and test rows overlap within a fold.")
        estimator = LGBMRegressor(
            **parameters,
            deterministic=True,
            force_col_wise=True,
            n_jobs=-1,
            verbosity=-1,
        )
        estimator.fit(matrix[train], y[train])
        fold_prediction = np.asarray(estimator.predict(matrix[test]), dtype=np.float64)
        prediction[test] = fold_prediction
        evaluated[test] = True
        fold_mae.append(float(np.mean(np.abs(y[test] - fold_prediction))))
        fold_rows.append(len(test))
    if not evaluated.any():
        raise ValueError("No rows were evaluated.")
    return OutOfFoldRegression(prediction, evaluated, fold_mae, fold_rows)


def cross_category_calibrated_probabilities(
    target: Sequence[float],
    prediction: Sequence[float],
    categories: Sequence[str],
    groups: Sequence[str],
    folds: Sequence[Fold],
    *,
    minimum_rows: int,
    minimum_channels: int,
    chronological: bool = False,
) -> list[dict[str, float] | None]:
    """Calibrate every test fold without reading that fold's outcomes."""
    y, category_values = _arrays(target, categories)
    assert category_values is not None
    predicted = np.asarray(prediction, dtype=np.float64)
    group_values = np.asarray(groups).astype(str)
    if len(predicted) != len(y) or len(group_values) != len(y):
        raise ValueError("Calibration inputs must align.")
    finite = np.isfinite(predicted)
    result: list[dict[str, float] | None] = [None] * len(y)
    prior_test: list[int] = []
    for fold in folds:
        test = np.asarray(fold.test, dtype=int)
        if chronological:
            available = np.zeros(len(y), dtype=bool)
            available[prior_test] = True
            available &= finite
        else:
            available = finite.copy()
            available[test] = False
        if not available.any():
            prior_test.extend(map(int, test))
            continue

        general = ResidualDistributionCalibrator().fit(
            y[available].tolist(),
            predicted[available].tolist(),
        )
        calibrators: dict[str, ResidualDistributionCalibrator] = {}
        for category in np.unique(category_values[test]):
            category_mask = available & (category_values == category)
            if (
                int(category_mask.sum()) >= minimum_rows
                and len(np.unique(group_values[category_mask])) >= minimum_channels
            ):
                calibrators[str(category)] = ResidualDistributionCalibrator().fit(
                    y[category_mask].tolist(),
                    predicted[category_mask].tolist(),
                )
        for index in test:
            if not finite[index]:
                continue
            calibrator = calibrators.get(str(category_values[index]), general)
            result[index] = calibrator.probabilities(float(predicted[index]))
        prior_test.extend(map(int, test))
    return result


def derived_classification_metrics(
    *,
    target: Sequence[float],
    prediction: Sequence[float],
    categories: Sequence[str],
    groups: Sequence[str],
    folds: Sequence[Fold],
    minimum_rows: int,
    minimum_channels: int,
    chronological: bool = False,
) -> dict[str, Any]:
    """Report calibrated derived-class metrics and category confusion matrices."""
    y, category_values = _arrays(target, categories)
    assert category_values is not None
    probabilities = cross_category_calibrated_probabilities(
        y.tolist(),
        prediction,
        category_values.tolist(),
        groups,
        folds,
        minimum_rows=minimum_rows,
        minimum_channels=minimum_channels,
        chronological=chronological,
    )
    indices = [index for index, row in enumerate(probabilities) if row is not None]
    if not indices:
        raise ValueError("No rows have leakage-safe category calibration.")
    rows = [probabilities[index] for index in indices]
    typed_rows = [row for row in rows if row is not None]
    labels = [performance_class(float(y[index])) for index in indices]
    predicted_labels = [
        max(CLASS_ORDER, key=lambda label: row[label]) for row in typed_rows
    ]
    category_confusion: dict[str, Any] = {}
    for category in sorted(set(category_values[indices].tolist())):
        positions = [
            position
            for position, index in enumerate(indices)
            if category_values[index] == category
        ]
        category_confusion[str(category)] = confusion_matrix(
            [labels[position] for position in positions],
            [predicted_labels[position] for position in positions],
            labels=list(CLASS_ORDER),
        ).tolist()
    return {
        "rows": len(indices),
        "macro_f1": float(
            f1_score(
                labels, predicted_labels, labels=list(CLASS_ORDER), average="macro"
            )
        ),
        "balanced_accuracy": float(balanced_accuracy_score(labels, predicted_labels)),
        "multiclass_brier": float(multiclass_brier(typed_rows, labels)),
        "expected_calibration_error": float(multiclass_ece(typed_rows, labels)),
        "class_order": list(CLASS_ORDER),
        "confusion_matrix_by_category": category_confusion,
    }
