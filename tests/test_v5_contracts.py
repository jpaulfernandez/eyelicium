from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from thumbnail_signal.service import v5 as v5_service
from thumbnail_signal.service.main import app, verify_hmac
from thumbnail_signal.service.schemas import V5AnalysisResponse
from thumbnail_signal.v4.config import load_yaml, project_root, sha256_file
from thumbnail_signal.v5.category import CategoryReference


@pytest.fixture
def client() -> TestClient:
    app.dependency_overrides[verify_hmac] = lambda: True
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def png_bytes() -> bytes:
    success, encoded = cv2.imencode(".png", np.zeros((32, 32, 3), dtype=np.uint8))
    assert success
    return encoded.tobytes()


def analysis_payload() -> dict[str, Any]:
    return {
        "version": "5.0.0",
        "report": {
            "verdict": {
                "headline": (
                    "This looks like your usual work, and it looks like other "
                    "Education thumbnails."
                ),
                "category_state": "typical",
                "channel_state": "unknown",
                "limitation": ("Being usual or unusual is not the same as being good."),
            },
            "category_typicality": {
                "label": "Education",
                "counts": {
                    "per_hundred_more_typical": 10,
                    "per_hundred_less_typical": 90,
                    "percentile": 90.0,
                },
                "state": "typical",
                "reference_rows": 9565,
                "reference_channels": 93,
                "fallback_used": False,
                "sentence": (
                    "About 10 in 100 Education thumbnails we measured sit "
                    "closer to the middle than yours."
                ),
            },
            "channel_typicality": None,
            "convention_gap": {"available": False, "reason": "stub"},
            "category_fit": {"available": False, "reason": "stub"},
            "checks": [],
            "observations": [],
        },
        "technical": {"available": True},
        "summary": {
            "state": "strong",
            "headline": "Strong framework alignment for Education",
            "explanation": "The measured checks sit in the stronger range.",
            "limitation": (
                "This is a design assessment, not a prediction of CTR or views."
            ),
        },
        "framework": {
            "version": "5.0.0",
            "source_rubric_version": "5.0.0",
            "score": 70.0,
            "coverage": 1.0,
            "minimum_coverage": 0.8,
            "band": "strong",
            "available": True,
            "withheld_reason": None,
            "reference": {
                "type": "category",
                "label": "Education",
                "rows": 9565,
                "channels": 93,
                "category": "education",
            },
            "criteria": [],
            "unusual_candidate": False,
            "recognition": None,
            "semantic_model": None,
        },
        "category_context": {
            "requested_category": "education",
            "requested_label": "Education",
            "reference_category": "education",
            "reference_label": "Education",
            "fallback_used": False,
            "fallback_reason": None,
            "percentile": 90.0,
            "reference_rows": 9565,
            "reference_channels": 93,
        },
        "experimental_model": {
            "available": True,
            "status": "available",
            "version": "5.1.0-experimental",
            "reason": None,
            "classification": {
                "suggestions": [
                    {
                        "category_id": "27",
                        "label": "Education",
                        "probability": 0.61,
                    },
                    {
                        "category_id": "28",
                        "label": "Science & Technology",
                        "probability": 0.19,
                    },
                    {
                        "category_id": "22",
                        "label": "People & Blogs",
                        "probability": 0.08,
                    },
                ],
                "macro_f1": 0.5638765395895465,
                "balanced_accuracy": 0.6112839957600917,
                "caveat": (
                    "This is a model suggestion, not a replacement for the "
                    "creator's category choice."
                ),
            },
            "regression": {
                "estimate_log_ratio": 0.04,
                "direction": "near_baseline_signal",
                "decision_grade": False,
                "validation": {
                    "r2": 0.0030282309685274456,
                    "mae": 0.8248284933023508,
                    "spearman": 0.07553514687727489,
                    "pairwise_accuracy": 0.5327738967519894,
                },
                "caveat": (
                    "The held-out regression result is too weak for publishing "
                    "or performance decisions."
                ),
            },
            "feature_coverage": 1.0,
            "missing_features": [],
            "decision_role": "research_only",
            "rubric_affected": False,
            "artifacts": {},
        },
        "recommendations": [],
        "overlays": {},
        "evidence": {
            "framework_version": "5.0.0",
            "rubric_version": "5.0.0",
            "category_reference_version": "5.0.0",
            "reference_rows": 9565,
            "reference_channels": 93,
            "measurement_coverage": 1.0,
            "fallback_reason": None,
            "execution": {
                "decision_layer": "deterministic_weighted_rubric",
                "performance_targets_used": False,
            },
            "weight_policy": {
                "mode": "fixed_versioned",
                "learned_from_performance": False,
                "adjusted_by_category": False,
            },
            "artifact_ids": {},
            "image_retention_policy": "The image is not retained.",
            "image_retained": False,
            "performance_labels_used": False,
        },
    }


def test_category_reference_is_label_free_verified_and_falls_back() -> None:
    reference = CategoryReference()
    education = reference.resolve("Education")
    assert education.reference_category == "education"
    assert education.fallback_used is False
    assert education.reference_rows == 9565

    beauty = reference.resolve("Beauty and fashion")
    assert beauty.requested_category == "beauty_fashion"
    assert beauty.reference_category == "general"
    assert beauty.fallback_used is True
    assert beauty.reference_rows == 42488
    assert beauty.fallback_reason

    artifact = project_root() / "artifacts/v5/category-reference.json"
    payload = json.loads(artifact.read_text(encoding="utf-8"))
    assert payload["view_labels_used"] is False
    assert payload["framework_config_sha256"] == sha256_file("config/v5/framework.yaml")
    assert payload["rubric_config_sha256"] == sha256_file("config/v5/rubric.yaml")
    assert reference.artifact_sha256 == sha256_file(artifact)


def test_v5_version_declares_the_locked_execution_contract(client: TestClient) -> None:
    response = client.get("/v5/version")
    assert response.status_code == 200
    payload = response.json()
    assert payload["version"] == "5.0.0"
    assert payload["status"] == "ACTIVE"
    assert payload["reference_thumbnails"] == 42488
    assert payload["execution"]["decision_layer"] == ("deterministic_weighted_rubric")
    assert payload["execution"]["performance_targets_used"] is False
    assert payload["execution"]["supervised_regression_used"] is False
    assert payload["execution"]["supervised_classification_used"] is False


def test_readiness_prioritizes_the_active_v5_framework(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        v5_service,
        "semantic_model_status",
        lambda: {
            "available": True,
            "model_id": "openai/clip-vit-base-patch32",
            "revision": "test",
            "reason": None,
        },
    )
    response = client.get("/ready")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["framework_ready"] is True
    assert payload["framework_version"] == "5.0.0"
    assert payload["release_status"] == "V5_FRAMEWORK_ACTIVE"
    assert payload["semantic_model"]["available"] is True
    assert "legacy_prediction" in payload


def test_readiness_is_degraded_when_semantic_model_is_missing(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        v5_service,
        "semantic_model_status",
        lambda: {
            "available": False,
            "model_id": "openai/clip-vit-base-patch32",
            "revision": "test",
            "reason": "Pinned semantic model is not cached.",
        },
    )
    payload = client.get("/ready").json()
    assert payload["status"] == "degraded"
    assert payload["framework_ready"] is False
    assert payload["semantic_model"]["available"] is False
    assert payload["framework_reason"] == "Pinned semantic model is not cached."


def test_v5_route_requires_only_image_title_and_category(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    def fake_analysis(
        image: np.ndarray,
        title: str,
        category: str,
    ) -> dict[str, Any]:
        captured.update(
            {
                "shape": image.shape,
                "title": title,
                "category": category,
            }
        )
        return analysis_payload()

    monkeypatch.setattr(v5_service, "analyse_candidate", fake_analysis)
    response = client.post(
        "/v5/analyses",
        files={"image": ("draft.png", png_bytes(), "image/png")},
        data={"title": "A proposed title", "category": "education"},
    )
    assert response.status_code == 200
    assert captured["title"] == "A proposed title"
    assert captured["category"] == "education"
    assert response.json()["framework"]["score"] == 70.0
    assert "performance_prediction" not in response.json()
    assert response.json()["experimental_model"]["available"] is True


def test_v5_route_wraps_opencv_failures_as_retryable(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def failed_analysis(
        _image: np.ndarray,
        _title: str,
        _category: str,
    ) -> dict[str, Any]:
        raise cv2.error("simulated detector failure")

    monkeypatch.setattr(v5_service, "analyse_candidate", failed_analysis)
    response = client.post(
        "/v5/analyses",
        files={"image": ("draft.png", png_bytes(), "image/png")},
        data={"title": "A proposed title", "category": "education"},
    )

    assert response.status_code == 503
    assert response.json()["error"] == {
        "code": "visual_measurement_unavailable",
        "message": "A visual detector could not complete the review. Please retry.",
        "request_id": response.json()["error"]["request_id"],
        "retryable": True,
    }


def test_v5_route_rejects_an_unconfirmed_category(client: TestClient) -> None:
    response = client.post(
        "/v5/analyses",
        files={"image": ("draft.png", png_bytes(), "image/png")},
        data={"title": "A proposed title", "category": "not-a-category"},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_category"


def test_v5_schema_has_no_performance_namespace() -> None:
    response = V5AnalysisResponse(**analysis_payload()).model_dump()
    assert response["framework"]["score"] == 70.0
    prohibited = {
        "performance_prediction",
        "relative_lift",
        "class_probabilities",
        "predicted_ctr",
        "predicted_views",
    }
    assert prohibited.isdisjoint(response)
    assert response["evidence"]["performance_labels_used"] is False
    assert response["experimental_model"]["regression"]["decision_grade"] is False


def test_v5_analysis_uses_category_context_and_no_channel_history(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    criterion_keys = [
        "small_screen_readability",
        "visual_hierarchy",
        "subject_separation",
        "controlled_clutter",
        "title_thumbnail_complementarity",
        "emotional_visual_hook",
        "category_fit",
    ]
    criteria = [
        {
            "key": key,
            "label": key.replace("_", " ").title(),
            "declared_weight": 1 / 7,
            "formula": f"measure({key})",
            "evidence_type": "research-informed measurement",
            "sources": ["config/v5/rubric.yaml"],
            "score": 70.0 - index,
            "coverage": 1.0,
            "band": "mixed",
            "band_reference": "category",
            "corpus_direction": "not_tested",
            "measured_inputs": [],
        }
        for index, key in enumerate(criterion_keys)
    ]
    measurement = SimpleNamespace(
        rubric={
            "version": "5.0.0",
            "score": 70.0,
            "score_coverage": 1.0,
            "minimum_score_coverage": 0.8,
            "available": True,
            "withheld_reason": None,
            "criteria": criteria,
            "recognition": {"available": True},
            "semantic_model": {"available": True},
        }
    )

    class FakeEngine:
        def measure(self, *_args: Any, **kwargs: Any) -> Any:
            assert kwargs["recent_channel_embeddings"] == []
            assert kwargs["band_reference"] == "category"
            assert kwargs["context_scores"]
            return measurement

    monkeypatch.setattr(v5_service, "rubric_engine", lambda: FakeEngine())
    monkeypatch.setattr(v5_service, "extract_overlay_geometry", lambda _image: {})
    captured_category: dict[str, Any] = {}

    def fake_experimental(
        _measurement: Any,
        _title: str,
        category: str | None = None,
    ) -> dict[str, Any]:
        captured_category["category"] = category
        return analysis_payload()["experimental_model"]

    monkeypatch.setattr(
        v5_service,
        "predict_experimental_model",
        fake_experimental,
    )

    result = v5_service.analyse_candidate(
        np.zeros((32, 32, 3), dtype=np.uint8),
        "A proposed title",
        "education",
    )
    assert result["summary"]["state"] == "strong"
    assert len(result["recommendations"]) <= 3
    assert result["evidence"]["image_retained"] is False
    assert result["evidence"]["performance_labels_used"] is False
    assert "performance_prediction" not in result
    assert result["experimental_model"]["rubric_affected"] is False
    # The creator-confirmed category reaches the model layer as a reference,
    # never as a channel identifier or performance label.
    assert captured_category["category"] == "education"
    assert result["report"]["verdict"]["channel_state"] == "unknown"
    assert result["technical"]["rubric"]["note"].startswith(
        "The seven-criterion score is a fixed weighted formula"
    )


def test_v5_weights_are_fixed_and_category_independent() -> None:
    framework = load_yaml("config/v5/framework.yaml")
    rubric = load_yaml("config/v5/rubric.yaml")
    assert framework["status"] == "ACTIVE"
    assert framework["execution"]["category_weights_learned"] is False
    assert framework["execution"]["performance_targets_used"] is False
    assert rubric["weight_policy"]["mode"] == "fixed_versioned"
    assert rubric["weight_policy"]["adjusted_by_category"] is False
    weights = [float(row["weight"]) for row in rubric["criteria"].values()]
    assert sum(weights) == pytest.approx(1.0)
    assert list(rubric["criteria"])[-1] == "category_fit"


def test_v5_category_distribution_contains_no_performance_labels() -> None:
    path = project_root() / "artifacts/v5/category-rubric-reference.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["schema_version"] == "thumbnail-signal-v5-rubric-reference-v1"
    assert payload["view_labels_used"] is False
    assert payload["performance_labels_used"] is False
    assert len(payload["niches"]["general"]["overall"]) == 42488


def test_v5_versioned_artifacts_exist() -> None:
    root = project_root()
    required = (
        "v5.md",
        "config/v5/framework.yaml",
        "config/v5/rubric.yaml",
        "artifacts/v5/category-rubric-reference.json",
        "artifacts/v5/category-reference.json",
        "artifacts/v5/implementation-manifest.json",
        "config/v5/multitask-runtime.yaml",
        "artifacts/v5/multitask-model.pt",
        "artifacts/v5/multitask-preprocessor.joblib",
        "artifacts/v5/multitask-evaluation.json",
        "src/thumbnail_signal/service/v5.py",
        "src/thumbnail_signal/v5/runtime.py",
    )
    assert all(Path(root / path).is_file() for path in required)


def test_v5_implementation_manifest_verifies_every_entry() -> None:
    root = project_root()
    manifest_path = root / "artifacts/v5/implementation-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["schema_version"] == "thumbnail-signal-v5-framework-manifest-v3"
    assert manifest["status"] == "ACTIVE"
    assert manifest["performance_prediction_enabled"] is False
    assert manifest["supervised_regression_used"] is False
    assert manifest["supervised_classification_used"] is False
    assert manifest["experimental_model_connected"] is True
    assert manifest["experimental_supervised_regression_exposed"] is True
    assert manifest["experimental_supervised_classification_exposed"] is True
    assert manifest["experimental_regression_decision_grade"] is False
    for entry in manifest["files"]:
        assert sha256_file(root / entry["path"]) == entry["sha256"]


def test_v5_interface_avoids_performance_claims_and_legacy_api() -> None:
    root = project_root()
    source = "\n".join(
        path.read_text(encoding="utf-8")
        for path in (
            root / "web/src/app/score/ScoreClient.tsx",
            root / "web/src/components/v5/ScoreResult.tsx",
            root / "web/src/app/how-we-score/page.tsx",
        )
    ).lower()
    for prohibited in (
        "ctr score",
        "viral score",
        "predicted views",
        "performance_prediction",
        "analyseThumbnailV3",
        "/v3/analyses",
    ):
        assert prohibited.lower() not in source
