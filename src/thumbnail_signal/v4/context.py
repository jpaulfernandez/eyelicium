"""Causal channel-context features shared by evaluation and live inference."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np

from thumbnail_signal.v4.labels import OUTPERFORM_RATIO, UNDERPERFORM_RATIO

PRIOR_OUTCOME_WINDOW = 20
RELATIVE_THUMBNAIL_WINDOW = 20
MAX_RELATIVE_Z = 5.0
RELATIVE_STD_FLOOR = 1e-4

HISTORY_FEATURE_NAMES = (
    "history.log_age_days",
    "history.log_expected_baseline_views",
    "history.prior_upload_fraction",
)
DURATION_FEATURE_NAME = "duration.log_seconds"

PRIOR_PERFORMANCE_FEATURE_NAMES = (
    "prior_performance.coverage",
    "prior_performance.mean",
    "prior_performance.median",
    "prior_performance.standard_deviation",
    "prior_performance.last",
    "prior_performance.mean_last_3",
    "prior_performance.mean_last_5",
    "prior_performance.mean_last_10",
    "prior_performance.median_last_3",
    "prior_performance.median_last_5",
    "prior_performance.median_last_10",
    "prior_performance.recency_weighted_mean",
    "prior_performance.linear_trend",
    "prior_performance.short_minus_long_mean",
    "prior_performance.positive_fraction",
    "prior_performance.outperform_fraction",
    "prior_performance.underperform_fraction",
    "prior_performance.mean_absolute",
)

RELATIVE_SUMMARY_FEATURE_NAMES = (
    "relative_thumbnail.mean_absolute_z",
    "relative_thumbnail.maximum_absolute_z",
    "relative_thumbnail.fraction_absolute_z_over_1",
    "relative_thumbnail.fraction_absolute_z_over_2",
    "relative_thumbnail.mean_absolute_delta",
    "relative_thumbnail.maximum_absolute_delta",
    "relative_thumbnail.reference_coverage",
)


def relative_delta_feature_names(raw_names: Sequence[str]) -> tuple[str, ...]:
    """Return the stable feature namespace for channel-relative measurements."""
    return tuple(f"relative.raw.{name}.delta" for name in raw_names)


def prior_performance_vector(values: Sequence[float]) -> np.ndarray:
    """Summarize strictly earlier relative-performance outcomes.

    The values must already be ordered from oldest to newest. Only the trailing
    window is used, matching the context available to a live channel scan.
    """
    finite = np.asarray(values, dtype=np.float64).reshape(-1)
    finite = finite[np.isfinite(finite)][-PRIOR_OUTCOME_WINDOW:]
    result = np.full(len(PRIOR_PERFORMANCE_FEATURE_NAMES), np.nan, dtype=np.float32)
    if finite.size == 0:
        return result

    def mean_last(size: int) -> float:
        return float(np.mean(finite[-size:]))

    def median_last(size: int) -> float:
        return float(np.median(finite[-size:]))

    weights = np.exp(np.linspace(-2.0, 0.0, finite.size))
    weights /= weights.sum()
    trend = (
        float(np.polyfit(np.arange(finite.size, dtype=np.float64), finite, 1)[0])
        if finite.size > 1
        else 0.0
    )
    result[:] = (
        finite.size / PRIOR_OUTCOME_WINDOW,
        float(np.mean(finite)),
        float(np.median(finite)),
        float(np.std(finite)),
        float(finite[-1]),
        mean_last(3),
        mean_last(5),
        mean_last(10),
        median_last(3),
        median_last(5),
        median_last(10),
        float(np.dot(finite, weights)),
        trend,
        mean_last(3) - mean_last(10),
        float(np.mean(finite > 0.0)),
        float(np.mean(finite > math.log(OUTPERFORM_RATIO))),
        float(np.mean(finite < math.log(UNDERPERFORM_RATIO))),
        float(np.mean(np.abs(finite))),
    )
    return result


def prior_performance_feature_values(
    values: Sequence[float],
) -> dict[str, float]:
    """Build named live features from earlier channel outcomes."""
    vector = prior_performance_vector(values)
    return {
        name: float(value)
        for name, value in zip(PRIOR_PERFORMANCE_FEATURE_NAMES, vector)
        if np.isfinite(value)
    }


def _column_location_and_scale(history: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    means = np.full(history.shape[1], np.nan, dtype=np.float64)
    scales = np.full(history.shape[1], np.nan, dtype=np.float64)
    for column in range(history.shape[1]):
        values = history[:, column]
        values = values[np.isfinite(values)]
        if values.size:
            means[column] = float(np.mean(values))
            scales[column] = float(np.std(values))
    return means, scales


def relative_thumbnail_vectors(
    current: Sequence[float] | np.ndarray,
    history: Sequence[Sequence[float]] | np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Compare one thumbnail with only its channel's earlier thumbnails."""
    current_values = np.asarray(current, dtype=np.float64).reshape(-1)
    history_values = np.asarray(history, dtype=np.float64)
    if history_values.ndim != 2:
        raise ValueError("Thumbnail history must be a two-dimensional matrix.")
    if history_values.shape[1] != current_values.size:
        raise ValueError("Current and historical thumbnail features must align.")
    history_values = history_values[-RELATIVE_THUMBNAIL_WINDOW:]

    delta = np.full(current_values.size, np.nan, dtype=np.float32)
    summary = np.full(len(RELATIVE_SUMMARY_FEATURE_NAMES), np.nan, dtype=np.float32)
    if history_values.shape[0] == 0:
        return delta, summary

    means, scales = _column_location_and_scale(history_values)
    raw_delta = current_values - means
    valid_delta = np.isfinite(raw_delta)
    delta[valid_delta] = raw_delta[valid_delta]

    valid_z = valid_delta & np.isfinite(scales) & (scales > RELATIVE_STD_FLOOR)
    z_scores = np.full(current_values.size, np.nan, dtype=np.float64)
    z_scores[valid_z] = np.clip(
        raw_delta[valid_z] / scales[valid_z],
        -MAX_RELATIVE_Z,
        MAX_RELATIVE_Z,
    )
    absolute_z = np.abs(z_scores[np.isfinite(z_scores)])
    absolute_delta = np.abs(raw_delta[valid_delta])
    if absolute_z.size and absolute_delta.size:
        summary[:] = (
            float(np.mean(absolute_z)),
            float(np.max(absolute_z)),
            float(np.mean(absolute_z > 1.0)),
            float(np.mean(absolute_z > 2.0)),
            float(np.mean(absolute_delta)),
            float(np.max(absolute_delta)),
            min(history_values.shape[0], RELATIVE_THUMBNAIL_WINDOW)
            / RELATIVE_THUMBNAIL_WINDOW,
        )
    return delta, summary


def relative_thumbnail_feature_values(
    raw_values: Mapping[str, Any],
    reference_values: Mapping[str, Sequence[float]],
    raw_names: Sequence[str],
) -> dict[str, float]:
    """Build named relative features from live per-measurement references."""
    row_count = max(
        (len(reference_values.get(name, ())) for name in raw_names),
        default=0,
    )
    history = np.full((row_count, len(raw_names)), np.nan, dtype=np.float64)
    for column, name in enumerate(raw_names):
        values = np.asarray(reference_values.get(name, ()), dtype=np.float64)
        if values.size:
            history[-len(values) :, column] = values
    current = np.full(len(raw_names), np.nan, dtype=np.float64)
    for index, name in enumerate(raw_names):
        try:
            value = float(raw_values[name])
        except (KeyError, TypeError, ValueError):
            continue
        if np.isfinite(value):
            current[index] = value
    delta, summary = relative_thumbnail_vectors(current, history)
    names = (*relative_delta_feature_names(raw_names), *RELATIVE_SUMMARY_FEATURE_NAMES)
    values = np.concatenate([delta, summary])
    return {
        name: float(value) for name, value in zip(names, values) if np.isfinite(value)
    }
