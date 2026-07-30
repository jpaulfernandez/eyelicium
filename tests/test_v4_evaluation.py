from __future__ import annotations

import numpy as np
import pytest

from thumbnail_signal.v4.context import (
    PRIOR_PERFORMANCE_FEATURE_NAMES,
    RELATIVE_SUMMARY_FEATURE_NAMES,
    prior_performance_feature_values,
    prior_performance_vector,
    relative_thumbnail_feature_values,
    relative_thumbnail_vectors,
)
from thumbnail_signal.v4.evaluation import (
    Fold,
    ResidualDistributionCalibrator,
    assert_identical_ablation_folds,
    audit_channel_leakage,
    audit_fold_chronology,
    bootstrap_pairwise_interval,
    channel_holdout_folds,
    evaluate_regime_gates,
    multiclass_brier,
    multiclass_ece,
    one_standard_error_select,
    paired_bootstrap_mae_improvement,
    paired_bootstrap_pairwise_improvement,
    pairwise_accuracy,
    public_output_availability,
    rolling_chronological_folds,
)
from thumbnail_signal.v4.experiment import (
    cross_calibrated_probabilities,
    matrix_hash,
    out_of_fold_adaptive_regression,
    out_of_fold_ridge,
)


def test_ablation_folds_are_identical_and_channel_safe() -> None:
    groups = [f"channel-{index // 2}" for index in range(20)]
    folds = channel_holdout_folds(groups, n_splits=5)
    assert audit_channel_leakage(folds, groups) == []
    assert_identical_ablation_folds({"baseline": folds, "rubric": list(folds)})

    changed = list(folds)
    changed[0] = Fold(train=changed[0].test, test=changed[0].train)
    with pytest.raises(ValueError, match="identical folds"):
        assert_identical_ablation_folds({"baseline": folds, "changed": changed})


def test_rolling_folds_use_only_older_same_channel_rows() -> None:
    rows = [
        {
            "video_id": f"{channel}-{index}",
            "channel_id": channel,
            "published_at": f"2025-01-{index + 1:02d}T00:00:00+00:00",
        }
        for channel in ("a", "b")
        for index in range(25)
    ]
    folds = rolling_chronological_folds(rows, n_splits=5, minimum_history=20)
    assert len(folds) == 5
    assert audit_fold_chronology(folds, rows) == []


def test_one_standard_error_rule_selects_simpler_eligible_model() -> None:
    result = one_standard_error_select(
        {
            "simple": [1.00, 0.99, 1.00, 0.99, 1.00],
            "complex": [0.95, 1.01, 0.97, 1.02, 0.99],
        },
        complexity_order=["simple", "complex"],
    )
    assert result["best_mean_model"] == "complex"
    assert result["selected"] == "simple"


def test_paired_bootstrap_uses_paired_errors() -> None:
    y = np.ones(40)
    baseline = np.zeros(40)
    candidate = np.full(40, 0.9)
    result = paired_bootstrap_mae_improvement(
        y, baseline, candidate, resamples=300, seed=7
    )
    assert result["relative_improvement"] == pytest.approx(0.9)
    assert result["ci95"][0] > 0
    assert result["excludes_zero"] is True


def test_pairwise_metrics_and_interval_rank_within_channel() -> None:
    target = [0.0, 1.0, 2.0, 0.0, 2.0, 4.0]
    prediction = [0.0, 1.0, 2.0, 0.0, 2.0, 4.0]
    groups = ["a", "a", "a", "b", "b", "b"]
    accuracy, pairs = pairwise_accuracy(target, prediction, groups)
    low, high = bootstrap_pairwise_interval(
        target, prediction, groups, resamples=200, seed=2
    )
    assert accuracy == 1.0
    assert pairs == 6
    assert (low, high) == (1.0, 1.0)


def test_paired_pairwise_bootstrap_calculates_improvement() -> None:
    target = [0.0, 1.0, 2.0, 0.0, 1.0, 2.0]
    baseline = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
    candidate = target
    groups = ["a", "a", "a", "b", "b", "b"]
    result = paired_bootstrap_pairwise_improvement(
        target,
        baseline,
        candidate,
        groups,
        resamples=200,
        seed=3,
    )
    assert result["baseline_pairwise_accuracy"] == 0.5
    assert result["candidate_pairwise_accuracy"] == 1.0
    assert result["improvement"] == 0.5
    assert result["ci95"] == [0.5, 0.5]
    assert result["lower_bound_exceeds_zero"] is True


def passing_regime() -> dict[str, object]:
    return evaluate_regime_gates(
        mae_improvement={"relative_improvement": 0.06, "ci95": [0.01, 0.10]},
        pairwise=0.61,
        pairwise_lower_bound=0.55,
        baseline_pairwise=0.57,
        pairwise_improvement_lower_bound=0.01,
        brier=0.40,
        baseline_brier=0.45,
        ece=0.08,
        image_shuffle_incremental_gain=-0.01,
        mismatch_incremental_gain=0.0,
    )


def test_controls_and_independent_output_gates() -> None:
    primary = passing_regime()
    secondary = passing_regime()
    secondary["ranking"] = {"passed": False}
    availability = public_output_availability(primary, secondary)
    assert availability == {
        "relative_lift": True,
        "classification_probability": True,
        "performance_ranking": False,
    }

    failed_control = evaluate_regime_gates(
        mae_improvement={"relative_improvement": 0.06, "ci95": [0.01, 0.10]},
        pairwise=0.61,
        pairwise_lower_bound=0.55,
        baseline_pairwise=0.57,
        pairwise_improvement_lower_bound=0.01,
        brier=0.40,
        baseline_brier=0.45,
        ece=0.08,
        image_shuffle_incremental_gain=0.001,
        mismatch_incremental_gain=0.0,
    )
    assert failed_control["controls"]["passed"] is False
    assert failed_control["passed"] is False


def test_residual_calibration_is_derived_from_regression_residuals() -> None:
    calibrator = ResidualDistributionCalibrator().fit(
        [-0.4, -0.1, 0.0, 0.2, 0.6],
        [-0.2, -0.2, 0.0, 0.1, 0.3],
    )
    probabilities = calibrator.probabilities(0.0)
    assert sum(probabilities.values()) == pytest.approx(1.0)
    rows = [probabilities, probabilities]
    labels = ["neutral", "outperform"]
    assert 0 <= multiclass_brier(rows, labels) <= 2
    assert 0 <= multiclass_ece(rows, labels, bins=5) <= 1


def test_regression_runner_is_deterministic_on_identical_folds() -> None:
    features = np.arange(40, dtype=np.float64).reshape(20, 2)
    target = features[:, 0] * 0.2 - features[:, 1] * 0.1
    groups = [f"channel-{index // 4}" for index in range(20)]
    folds = channel_holdout_folds(groups, n_splits=5)
    first = out_of_fold_ridge(features, target, folds, alpha=1.0)
    second = out_of_fold_ridge(features, target, folds, alpha=1.0)
    assert np.allclose(first.prediction, second.prediction)
    assert first.fold_mae == second.fold_mae
    assert matrix_hash(features) == matrix_hash(features.copy())

    probabilities = cross_calibrated_probabilities(target, first.prediction, folds)
    assert all(row is not None for row in probabilities)


def test_causal_context_features_use_only_supplied_earlier_values() -> None:
    outcomes = [-0.4, -0.1, 0.2, 0.5]
    vector = prior_performance_vector(outcomes)
    named = prior_performance_feature_values(outcomes)
    assert len(vector) == len(PRIOR_PERFORMANCE_FEATURE_NAMES)
    assert named["prior_performance.last"] == pytest.approx(0.5)
    assert named["prior_performance.mean_last_3"] == pytest.approx(0.2)
    assert named["prior_performance.coverage"] == pytest.approx(0.2)

    delta, summary = relative_thumbnail_vectors(
        [4.0, 10.0],
        [[1.0, 8.0], [2.0, 10.0], [3.0, 12.0]],
    )
    assert delta.tolist() == pytest.approx([2.0, 0.0])
    assert len(summary) == len(RELATIVE_SUMMARY_FEATURE_NAMES)
    assert summary[-1] == pytest.approx(3 / 20)

    live = relative_thumbnail_feature_values(
        {"contrast": 4.0, "text": 10.0},
        {"contrast": [1.0, 2.0, 3.0], "text": [8.0, 10.0, 12.0]},
        ["contrast", "text"],
    )
    assert live["relative.raw.contrast.delta"] == pytest.approx(2.0)
    assert live["relative.raw.text.delta"] == pytest.approx(0.0)


def test_adaptive_regression_runner_is_deterministic() -> None:
    history = np.arange(60, dtype=np.float64).reshape(20, 3)
    adaptive = np.column_stack([history, np.sin(np.arange(20, dtype=np.float64))])
    target = history[:, 0] * 0.01 + adaptive[:, -1] * 0.1
    groups = [f"channel-{index // 4}" for index in range(20)]
    folds = channel_holdout_folds(groups, n_splits=5)
    settings = {
        "history_estimator": {"alpha": 10.0, "weight": 0.5},
        "adaptive_estimator": {
            "weight": 0.5,
            "objective": "huber",
            "n_estimators": 10,
            "learning_rate": 0.05,
            "max_depth": 2,
            "num_leaves": 3,
            "min_child_samples": 2,
            "reg_lambda": 1.0,
            "reg_alpha": 0.0,
            "colsample_bytree": 1.0,
            "random_state": 7,
        },
    }
    first = out_of_fold_adaptive_regression(history, adaptive, target, folds, settings)
    second = out_of_fold_adaptive_regression(history, adaptive, target, folds, settings)
    assert np.allclose(first.prediction, second.prediction)
