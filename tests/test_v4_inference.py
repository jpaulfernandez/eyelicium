from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from lightgbm import LGBMRegressor

from thumbnail_signal.v4 import inference


def bundle_payload() -> dict[str, Any]:
    return {
        "schema_version": inference.BUNDLE_SCHEMA_VERSION,
        "model_version": "4.1.0-test",
        "outputs": [
            "relative_lift",
            "classification_probability",
            "performance_ranking",
        ],
        "feature_names": ["raw.signal", "rubric.overall"],
        "fill_values": [0.0, 50.0],
        "scaler": {
            "mean": [0.0, 50.0],
            "scale": [1.0, 10.0],
        },
        "ridge": {
            "coefficients": [0.5, 0.0],
            "intercept": 0.0,
        },
        "calibration_residuals": [-0.5, 0.0, 0.5],
        "minimum_feature_coverage": 0.5,
    }


@pytest.fixture
def released_runtime(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path
    bundle_path = root / "artifacts/v4/inference-bundle.json"
    bundle_path.parent.mkdir(parents=True)
    bundle_path.write_text(json.dumps(bundle_payload()), encoding="utf-8")
    digest = hashlib.sha256(bundle_path.read_bytes()).hexdigest()

    monkeypatch.setenv("THUMBNAIL_SIGNAL_ROOT", str(root))
    monkeypatch.setattr(
        inference,
        "release_artifact",
        lambda: {
            "inference_bundle": {
                "published": True,
                "artifact": "artifacts/v4/inference-bundle.json",
                "sha256": digest,
                "schema_version": inference.BUNDLE_SCHEMA_VERSION,
                "model_version": "4.1.0-test",
            }
        },
    )
    monkeypatch.setattr(
        inference,
        "output_state",
        lambda output: {
            "available": True,
            "output": output,
            "release_artifact": inference.RELEASE_ARTIFACT_PATH,
        },
    )
    inference._load_verified_bundle.cache_clear()
    yield bundle_path
    inference._load_verified_bundle.cache_clear()


def test_released_bundle_drives_candidate_values(released_runtime: Path) -> None:
    prediction = inference.candidate_prediction(
        {"raw.signal": 2.0, "rubric.overall": 80.0},
        prediction_horizon_days=14.0,
    )

    assert prediction["available"] is True
    assert prediction["model_version"] == "4.1.0-test"
    assert prediction["relative_lift"] == pytest.approx(1.718281828)
    assert prediction["predicted_class"] == "outperform"
    assert sum(prediction["probabilities"].values()) == pytest.approx(1.0)
    assert prediction["prediction_horizon_days"] == 14.0
    assert prediction["feature_coverage"] == 1.0


def test_released_bundle_drives_candidate_order(released_runtime: Path) -> None:
    prediction = inference.ranking_prediction(
        [
            {"raw.signal": 1.0, "rubric.overall": 60.0},
            {"raw.signal": 2.0, "rubric.overall": 60.0},
        ]
    )

    assert prediction["available"] is True
    assert prediction["ordering"] == [
        {"candidate": 2, "predicted_residual": 1.0, "rank": 1},
        {"candidate": 1, "predicted_residual": 0.5, "rank": 2},
    ]


def test_runtime_fails_closed_when_bundle_checksum_is_wrong(
    released_runtime: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        inference,
        "release_artifact",
        lambda: {
            "inference_bundle": {
                "published": True,
                "artifact": "artifacts/v4/inference-bundle.json",
                "sha256": "0" * 64,
                "schema_version": inference.BUNDLE_SCHEMA_VERSION,
                "model_version": "4.1.0-test",
            }
        },
    )
    inference._load_verified_bundle.cache_clear()

    prediction = inference.candidate_prediction(
        {"raw.signal": 2.0, "rubric.overall": 80.0}
    )

    assert prediction["available"] is False
    assert set(prediction) == {
        "available",
        "output",
        "reason",
        "release_artifact",
    }
    assert "checksum" in prediction["reason"]


def test_failed_release_never_attempts_to_load_a_bundle(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        inference,
        "output_state",
        lambda output: {
            "available": False,
            "output": output,
            "reason": "Both v4 regimes failed.",
            "release_artifact": inference.RELEASE_ARTIFACT_PATH,
        },
    )

    def unexpected_release_read() -> dict[str, Any]:
        raise AssertionError("A failed release must not load a bundle.")

    monkeypatch.setattr(inference, "release_artifact", unexpected_release_read)
    prediction = inference.candidate_prediction({"raw.signal": 2.0})

    assert prediction == {
        "available": False,
        "output": "relative_lift",
        "reason": "Both v4 regimes failed.",
        "release_artifact": inference.RELEASE_ARTIFACT_PATH,
    }


def test_live_feature_namespace_includes_model_blocks() -> None:
    features = inference.candidate_feature_values(
        raw_values={"sal_gini": 0.4},
        rubric={
            "score": 75.0,
            "criteria": [{"key": "visual_hook", "score": 82.0}],
        },
        image_embedding=[0.2, 0.4],
        title_embedding=[0.5, 0.25],
        context={
            "age_days": 14,
            "expected_baseline_views": 999,
            "prior_uploads": 25,
            "duration_seconds": 600,
            "niche": "technology",
        },
        prior_performance_values=[-0.2, 0.1, 0.4],
        raw_reference_values={"sal_gini": [0.1, 0.2, 0.3]},
    )

    assert features["raw.sal_gini"] == 0.4
    assert features["rubric.overall"] == 75.0
    assert features["rubric.visual_hook"] == 82.0
    assert features["image_embedding.0"] == 0.2
    assert features["title_embedding.1"] == 0.25
    assert features["title_image_interaction.0"] == pytest.approx(0.1)
    assert features["history.log_age_days"] > 0
    assert features["history.log_expected_baseline_views"] > 0
    assert features["history.prior_upload_fraction"] == 0.5
    assert features["duration.log_seconds"] > 0
    assert features["niche.technology"] == 1.0
    assert features["prior_performance.last"] == pytest.approx(0.4)
    assert features["relative.raw.sal_gini.delta"] == pytest.approx(0.2)


def test_adaptive_bundle_blends_verified_components() -> None:
    matrix = np.arange(6, dtype=np.float64).reshape(-1, 1)
    target = np.asarray([-0.2, -0.1, 0.0, 0.2, 0.3, 0.4])
    tree = LGBMRegressor(
        objective="huber",
        n_estimators=5,
        max_depth=2,
        num_leaves=3,
        min_child_samples=1,
        verbosity=-1,
        random_state=7,
    ).fit(matrix, target)
    payload = {
        "schema_version": inference.ADAPTIVE_BUNDLE_SCHEMA_VERSION,
        "model_version": "4.1.0-test",
        "outputs": ["relative_lift"],
        "history_component": {
            "feature_names": ["history.signal"],
            "fill_values": [0.0],
            "scaler": {"mean": [0.0], "scale": [1.0]},
            "ridge": {"coefficients": [0.2], "intercept": 0.0},
            "weight": 0.5,
        },
        "adaptive_component": {
            "feature_names": ["adaptive.signal"],
            "lightgbm_model": tree.booster_.model_to_string(),
            "weight": 0.5,
        },
        "calibration_residuals": [-0.2, 0.0, 0.2],
        "minimum_feature_coverage": 1.0,
        "minimum_history_coverage": 1.0,
    }
    bundle = inference.AdaptiveInferenceBundle.from_payload(payload)
    predicted, coverage = bundle.predict_residual(
        {"history.signal": 2.0, "adaptive.signal": 3.0}
    )
    expected = 0.5 * 0.4 + 0.5 * float(tree.predict([[3.0]])[0])
    assert predicted == pytest.approx(expected)
    assert coverage == 1.0
