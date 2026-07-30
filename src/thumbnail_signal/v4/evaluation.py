"""Leakage-safe v4 evaluation and independently gated output helpers."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
from sklearn.model_selection import GroupKFold  # type: ignore[import-untyped]

from thumbnail_signal.v4.labels import OUTPERFORM_RATIO, UNDERPERFORM_RATIO


@dataclass(frozen=True)
class Fold:
    train: tuple[int, ...]
    test: tuple[int, ...]

    def as_dict(self) -> dict[str, list[int]]:
        return {"train": list(self.train), "test": list(self.test)}


def channel_holdout_folds(groups: Sequence[str], *, n_splits: int = 5) -> list[Fold]:
    values = np.asarray(groups)
    if len(np.unique(values)) < n_splits:
        raise ValueError("The number of channels must be at least n_splits.")
    placeholder = np.zeros((len(values), 1), dtype=np.float64)
    splitter = GroupKFold(n_splits=n_splits)
    return [
        Fold(tuple(map(int, train)), tuple(map(int, test)))
        for train, test in splitter.split(placeholder, groups=values)
    ]


def _boundary_after_ties(
    indices: Sequence[int],
    rows: Sequence[Mapping[str, Any]],
    position: int,
) -> int:
    """Move a fold boundary past uploads that share the preceding timestamp.

    Channels publish catalog batches at one identical second. Splitting inside
    such a group would put a simultaneous upload in train and its twin in test,
    which is not a strictly earlier observation.
    """
    if position <= 0 or position >= len(indices):
        return position
    previous = str(rows[indices[position - 1]].get("published_at") or "")
    while (
        position < len(indices)
        and str(rows[indices[position]].get("published_at") or "") == previous
    ):
        position += 1
    return position


def rolling_chronological_folds(
    rows: Sequence[Mapping[str, Any]],
    *,
    n_splits: int = 5,
    minimum_history: int = 20,
) -> list[Fold]:
    """Create expanding-window folds within every channel.

    Each channel contributes only after ``minimum_history`` older rows. The
    same split index combines each channel's next chronological block, which
    keeps evaluation tractable while preserving an expanding origin.
    """
    if n_splits < 1 or minimum_history < 1:
        raise ValueError("n_splits and minimum_history must be positive.")
    by_channel: dict[str, list[int]] = {}
    for index, row in enumerate(rows):
        channel = row.get("channel_id")
        published = row.get("published_at")
        if channel is None or published is None:
            continue
        by_channel.setdefault(str(channel), []).append(index)
    for indices in by_channel.values():
        indices.sort(
            key=lambda index: (
                str(rows[index].get("published_at")),
                str(rows[index].get("video_id") or ""),
            )
        )

    folds: list[Fold] = []
    for split in range(n_splits):
        train: list[int] = []
        test: list[int] = []
        for indices in by_channel.values():
            if len(indices) <= minimum_history:
                continue
            boundaries = np.linspace(
                minimum_history,
                len(indices),
                n_splits + 1,
                dtype=int,
            )
            start = _boundary_after_ties(indices, rows, int(boundaries[split]))
            stop = _boundary_after_ties(indices, rows, int(boundaries[split + 1]))
            if stop <= start:
                continue
            train.extend(indices[:start])
            test.extend(indices[start:stop])
        if not train or not test:
            raise ValueError(
                "The rows do not support the requested chronological folds."
            )
        folds.append(Fold(tuple(sorted(train)), tuple(sorted(test))))
    return folds


def fold_signature(
    folds: Sequence[Fold],
) -> tuple[tuple[tuple[int, ...], tuple[int, ...]], ...]:
    return tuple((fold.train, fold.test) for fold in folds)


def assert_identical_ablation_folds(
    folds_by_ablation: Mapping[str, Sequence[Fold]],
) -> None:
    signatures = {
        name: fold_signature(folds) for name, folds in folds_by_ablation.items()
    }
    if len(set(signatures.values())) > 1:
        raise ValueError("All ablations must use identical folds.")


def audit_channel_leakage(
    folds: Sequence[Fold], groups: Sequence[str]
) -> list[dict[str, Any]]:
    values = np.asarray(groups)
    issues = []
    for index, fold in enumerate(folds):
        train_groups = set(values[list(fold.train)])
        test_groups = set(values[list(fold.test)])
        overlap = sorted(train_groups & test_groups)
        if overlap:
            issues.append({"fold": index, "overlapping_channels": overlap})
    return issues


def audit_chronological_leakage(
    rows: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Check that every declared history item predates its target upload."""
    by_id = {
        str(row.get("video_id")): row for row in rows if row.get("video_id") is not None
    }
    issues = []
    for row in rows:
        target_date = str(row.get("published_at") or "")
        for history_id in row.get("baseline_history_ids", []):
            history = by_id.get(str(history_id))
            if history is None:
                issues.append(
                    {
                        "video_id": row.get("video_id"),
                        "history_id": history_id,
                        "reason": "history_record_missing",
                    }
                )
                continue
            if str(history.get("published_at") or "") >= target_date:
                issues.append(
                    {
                        "video_id": row.get("video_id"),
                        "history_id": history_id,
                        "reason": "history_is_not_earlier",
                    }
                )
    return issues


def audit_fold_chronology(
    folds: Sequence[Fold], rows: Sequence[Mapping[str, Any]]
) -> list[dict[str, Any]]:
    """Check that same-channel training rows predate each fold's test rows."""
    issues: list[dict[str, Any]] = []
    for fold_index, fold in enumerate(folds):
        latest_train: dict[str, str] = {}
        for index in fold.train:
            channel = str(rows[index].get("channel_id") or "")
            published = str(rows[index].get("published_at") or "")
            latest_train[channel] = max(latest_train.get(channel, ""), published)
        for index in fold.test:
            channel = str(rows[index].get("channel_id") or "")
            published = str(rows[index].get("published_at") or "")
            if latest_train.get(channel, "") >= published:
                issues.append(
                    {
                        "fold": fold_index,
                        "video_id": rows[index].get("video_id"),
                        "reason": "same_channel_training_is_not_earlier",
                    }
                )
    return issues


def one_standard_error_select(
    fold_mae_by_model: Mapping[str, Sequence[float]],
    *,
    complexity_order: Sequence[str],
) -> dict[str, Any]:
    if not fold_mae_by_model:
        raise ValueError("At least one model is required.")
    summaries = {}
    for name, values in fold_mae_by_model.items():
        errors = np.asarray(values, dtype=np.float64)
        if errors.size < 2:
            raise ValueError(
                "One-standard-error selection requires at least two folds."
            )
        summaries[name] = {
            "mean_mae": float(errors.mean()),
            "standard_error": float(errors.std(ddof=1) / math.sqrt(errors.size)),
        }
    best_name = min(summaries, key=lambda name: summaries[name]["mean_mae"])
    threshold = (
        summaries[best_name]["mean_mae"] + summaries[best_name]["standard_error"]
    )
    selected = next(
        (
            name
            for name in complexity_order
            if name in summaries and summaries[name]["mean_mae"] <= threshold
        ),
        best_name,
    )
    return {
        "selected": selected,
        "best_mean_model": best_name,
        "one_standard_error_threshold": float(threshold),
        "models": summaries,
    }


def paired_bootstrap_mae_improvement(
    y_true: Sequence[float],
    baseline_prediction: Sequence[float],
    candidate_prediction: Sequence[float],
    *,
    resamples: int = 2000,
    seed: int = 20260726,
) -> dict[str, Any]:
    y = np.asarray(y_true, dtype=np.float64)
    baseline = np.asarray(baseline_prediction, dtype=np.float64)
    candidate = np.asarray(candidate_prediction, dtype=np.float64)
    if not (len(y) == len(baseline) == len(candidate)) or len(y) == 0:
        raise ValueError("Paired arrays must be non-empty and equal length.")

    baseline_errors = np.abs(y - baseline)
    candidate_errors = np.abs(y - candidate)
    baseline_mae = float(baseline_errors.mean())
    candidate_mae = float(candidate_errors.mean())
    improvement = (
        (baseline_mae - candidate_mae) / baseline_mae if baseline_mae > 0 else 0.0
    )

    rng = np.random.default_rng(seed)
    indices = rng.integers(0, len(y), size=(resamples, len(y)))
    base_samples = baseline_errors[indices].mean(axis=1)
    candidate_samples = candidate_errors[indices].mean(axis=1)
    boot = np.divide(
        base_samples - candidate_samples,
        base_samples,
        out=np.zeros_like(base_samples),
        where=base_samples > 0,
    )
    low, high = np.percentile(boot, [2.5, 97.5])
    return {
        "baseline_mae": baseline_mae,
        "candidate_mae": candidate_mae,
        "relative_improvement": float(improvement),
        "ci95": [float(low), float(high)],
        "excludes_zero": bool(low > 0 or high < 0),
    }


def pairwise_accuracy(
    target: Sequence[float],
    prediction: Sequence[float],
    groups: Sequence[str],
) -> tuple[float, int]:
    actual = np.asarray(target, dtype=np.float64)
    predicted = np.asarray(prediction, dtype=np.float64)
    channel = np.asarray(groups)
    correct = 0.0
    pairs = 0
    for group in np.unique(channel):
        indices = np.flatnonzero(channel == group)
        for left_offset, left in enumerate(indices):
            for right in indices[left_offset + 1 :]:
                delta = actual[left] - actual[right]
                if delta == 0:
                    continue
                predicted_delta = predicted[left] - predicted[right]
                correct += (
                    1.0
                    if predicted_delta * delta > 0
                    else 0.5
                    if predicted_delta == 0
                    else 0.0
                )
                pairs += 1
    return (correct / pairs if pairs else 0.5), pairs


def bootstrap_pairwise_interval(
    target: Sequence[float],
    prediction: Sequence[float],
    groups: Sequence[str],
    *,
    resamples: int = 2000,
    seed: int = 20260726,
) -> tuple[float, float]:
    actual = np.asarray(target, dtype=np.float64)
    predicted = np.asarray(prediction, dtype=np.float64)
    channel = np.asarray(groups)
    channels = np.unique(channel)
    per_channel = []
    for value in channels:
        mask = channel == value
        score, pairs = pairwise_accuracy(actual[mask], predicted[mask], channel[mask])
        if pairs:
            per_channel.append(score)
    if not per_channel:
        return 0.5, 0.5
    rng = np.random.default_rng(seed)
    values = np.asarray(per_channel)
    indices = rng.integers(0, len(values), size=(resamples, len(values)))
    boot = values[indices].mean(axis=1)
    low, high = np.percentile(boot, [2.5, 97.5])
    return float(low), float(high)


def paired_bootstrap_pairwise_improvement(
    target: Sequence[float],
    baseline_prediction: Sequence[float],
    candidate_prediction: Sequence[float],
    groups: Sequence[str],
    *,
    resamples: int = 2000,
    seed: int = 20260726,
) -> dict[str, Any]:
    """Bootstrap the paired channel-level pairwise-accuracy improvement."""
    actual = np.asarray(target, dtype=np.float64)
    baseline = np.asarray(baseline_prediction, dtype=np.float64)
    candidate = np.asarray(candidate_prediction, dtype=np.float64)
    channel = np.asarray(groups)
    if (
        not (len(actual) == len(baseline) == len(candidate) == len(channel))
        or len(actual) == 0
    ):
        raise ValueError("Paired arrays must be non-empty and equal length.")

    channel_deltas: list[float] = []
    weighted_correct_baseline = 0.0
    weighted_correct_candidate = 0.0
    total_pairs = 0
    for value in np.unique(channel):
        mask = channel == value
        baseline_score, baseline_pairs = pairwise_accuracy(
            actual[mask], baseline[mask], channel[mask]
        )
        candidate_score, candidate_pairs = pairwise_accuracy(
            actual[mask], candidate[mask], channel[mask]
        )
        if not baseline_pairs or baseline_pairs != candidate_pairs:
            continue
        channel_deltas.append(candidate_score - baseline_score)
        weighted_correct_baseline += baseline_score * baseline_pairs
        weighted_correct_candidate += candidate_score * candidate_pairs
        total_pairs += baseline_pairs
    if not channel_deltas or total_pairs == 0:
        raise ValueError("At least one channel with a comparable pair is required.")

    rng = np.random.default_rng(seed)
    values = np.asarray(channel_deltas, dtype=np.float64)
    indices = rng.integers(0, len(values), size=(resamples, len(values)))
    bootstrap = values[indices].mean(axis=1)
    low, high = np.percentile(bootstrap, [2.5, 97.5])
    return {
        "baseline_pairwise_accuracy": float(weighted_correct_baseline / total_pairs),
        "candidate_pairwise_accuracy": float(weighted_correct_candidate / total_pairs),
        "improvement": float(
            weighted_correct_candidate / total_pairs
            - weighted_correct_baseline / total_pairs
        ),
        "channel_mean_improvement": float(values.mean()),
        "ci95": [float(low), float(high)],
        "lower_bound_exceeds_zero": bool(low > 0),
        "pairs": int(total_pairs),
        "channels": len(values),
    }


class ResidualDistributionCalibrator:
    """Empirical class probabilities derived from OOF regression residuals."""

    def __init__(self) -> None:
        self.residuals = np.array([], dtype=np.float64)

    def fit(
        self, target: Sequence[float], oof_prediction: Sequence[float]
    ) -> ResidualDistributionCalibrator:
        target_values = np.asarray(target, dtype=np.float64)
        predictions = np.asarray(oof_prediction, dtype=np.float64)
        if len(target_values) != len(predictions) or len(target_values) == 0:
            raise ValueError(
                "Target and OOF prediction must have equal non-zero length."
            )
        self.residuals = np.sort(target_values - predictions)
        return self

    def _cdf(self, threshold: float) -> float:
        if self.residuals.size == 0:
            raise RuntimeError("Calibrator is not fitted.")
        return float(
            np.searchsorted(self.residuals, threshold, side="right")
            / self.residuals.size
        )

    def probabilities(self, predicted_y: float) -> dict[str, float]:
        under_threshold = math.log(UNDERPERFORM_RATIO) - float(predicted_y)
        over_threshold = math.log(OUTPERFORM_RATIO) - float(predicted_y)
        under = self._cdf(under_threshold)
        outperform = 1.0 - self._cdf(over_threshold)
        neutral = max(0.0, 1.0 - under - outperform)
        total = under + neutral + outperform
        return {
            "underperform": under / total,
            "neutral": neutral / total,
            "outperform": outperform / total,
        }


def multiclass_brier(
    probabilities: Sequence[Mapping[str, float]], labels: Sequence[str]
) -> float:
    classes = ("underperform", "neutral", "outperform")
    scores = []
    for probability, label in zip(probabilities, labels):
        scores.append(
            sum(
                (float(probability.get(name, 0.0)) - float(label == name)) ** 2
                for name in classes
            )
        )
    return float(np.mean(scores)) if scores else 0.0


def multiclass_ece(
    probabilities: Sequence[Mapping[str, float]],
    labels: Sequence[str],
    *,
    bins: int = 10,
) -> float:
    if not probabilities:
        return 0.0
    confidence = np.asarray([max(row.values()) for row in probabilities])
    predicted = [max(row, key=lambda name: float(row[name])) for row in probabilities]
    correct = np.asarray(
        [float(prediction == label) for prediction, label in zip(predicted, labels)]
    )
    edges = np.linspace(0.0, 1.0, bins + 1)
    error = 0.0
    for index in range(bins):
        mask = (confidence >= edges[index]) & (confidence < edges[index + 1])
        if index == bins - 1:
            mask |= confidence == 1.0
        if mask.any():
            error += float(mask.mean()) * abs(
                float(correct[mask].mean()) - float(confidence[mask].mean())
            )
    return float(error)


def evaluate_regime_gates(
    *,
    mae_improvement: Mapping[str, Any],
    pairwise: float,
    pairwise_lower_bound: float,
    baseline_pairwise: float,
    pairwise_improvement_lower_bound: float,
    brier: float,
    baseline_brier: float,
    ece: float,
    image_shuffle_incremental_gain: float,
    mismatch_incremental_gain: float,
) -> dict[str, Any]:
    regression = bool(
        float(mae_improvement["relative_improvement"]) >= 0.05
        and float(mae_improvement["ci95"][0]) > 0
    )
    ranking = bool(
        pairwise >= 0.58
        and pairwise - baseline_pairwise >= 0.02
        and pairwise_lower_bound > 0.50
        and pairwise_improvement_lower_bound > 0
    )
    calibration = bool(brier < baseline_brier and ece <= 0.10)
    controls = bool(
        image_shuffle_incremental_gain <= 0 and mismatch_incremental_gain <= 0
    )
    return {
        "regression": {"passed": regression},
        "ranking": {"passed": ranking},
        "calibration": {"passed": calibration},
        "controls": {"passed": controls},
        "passed": bool(regression and ranking and calibration and controls),
    }


def public_output_availability(
    primary: Mapping[str, Any], secondary: Mapping[str, Any]
) -> dict[str, bool]:
    regimes = (primary, secondary)
    regression = all(bool(regime["regression"]["passed"]) for regime in regimes)
    calibration = all(bool(regime["calibration"]["passed"]) for regime in regimes)
    ranking = all(bool(regime["ranking"]["passed"]) for regime in regimes)
    controls = all(bool(regime["controls"]["passed"]) for regime in regimes)
    return {
        "relative_lift": bool(regression and controls),
        "classification_probability": bool(regression and calibration and controls),
        "performance_ranking": bool(regression and ranking and controls),
    }
