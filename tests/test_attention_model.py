from __future__ import annotations

import json

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from thumbnail_signal.attention import (
    compare_candidates,
    model_status,
    score_candidate,
)
from thumbnail_signal.service.main import app, verify_hmac
from thumbnail_signal.v4.config import project_root


@pytest.fixture
def client() -> TestClient:
    app.dependency_overrides[verify_hmac] = lambda: True
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _image(seed: int = 7) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return rng.integers(0, 256, size=(360, 640, 3), dtype=np.uint8)


def _png_bytes(seed: int = 7) -> bytes:
    success, encoded = cv2.imencode(".png", _image(seed))
    assert success
    return encoded.tobytes()


def test_attention_artifact_has_a_position_controlled_research_contract() -> None:
    artifact = (
        project_root() / "artifacts" / "attention" / "first-look-general-v1.json"
    )
    payload = json.loads(artifact.read_text(encoding="utf-8"))
    assert payload["status"] == "research_preview"
    assert payload["study"]["completed_sessions"] == 33
    assert payload["study"]["choice_trials"] == 330
    assert payload["training_contract"]["nuisance_controls"] == [
        "exact_grid_position",
        "broad_content_category",
    ]
    assert payload["training_contract"]["title_used"] is False
    assert payload["training_contract"]["ctr_used"] is False
    assert payload["training_contract"]["quality_rubric_reweighted"] is False
    mobile_validation = payload["models"]["mobile"]["validation"]
    assert mobile_validation["split_unit"] == "fixed_grid"
    assert mobile_validation["image_probability_lift"] > 0


def test_attention_score_returns_mobile_and_desktop_without_performance_claims() -> None:
    result = score_candidate(_image(), "education")
    assert result["available"] is True
    assert 0 <= result["mobile"]["score"] <= 100
    assert 0 <= result["desktop"]["score"] <= 100
    assert result["mobile"]["confidence"] == "low"
    assert result["desktop"]["confidence"] == "very_low"
    for device in ("mobile", "desktop"):
        drivers = result[device]["drivers"]
        labels = [driver["label"] for driver in drivers]
        assert len(labels) == len(set(labels))
        assert all("Its current level" in driver["sentence"] for driver in drivers)
    assert result["title_used"] is False
    assert result["quality_score_affected"] is False
    assert result["performance_labels_used"] is False
    assert "CTR" in result["limitation"]


def test_identical_pair_has_no_artificial_preference() -> None:
    image = _image()
    result = compare_candidates(image, image.copy(), "general")
    for device in ("mobile", "desktop"):
        assert result[device]["verdict"] == "too_close"
        assert result[device]["bootstrap_lean_to_a"] == 0.5
        assert result[device]["score_a"] == result[device]["score_b"]
        assert result[device]["reasons"] == []


def test_attention_routes_are_connected(client: TestClient) -> None:
    version = client.get("/v1/attention/version")
    assert version.status_code == 200
    assert version.json()["available"] is True

    score = client.post(
        "/v1/attention/score",
        files={"image": ("draft.png", _png_bytes(), "image/png")},
        data={"category": "education"},
    )
    assert score.status_code == 200
    payload = score.json()
    assert payload["status"] == "research_preview"
    assert payload["mobile"]["score"] is not None
    assert payload["desktop"]["score"] is not None

    comparison = client.post(
        "/v1/attention/compare",
        files=[
            ("image_a", ("a.png", _png_bytes(3), "image/png")),
            ("image_b", ("b.png", _png_bytes(4), "image/png")),
        ],
        data={"category": "gaming"},
    )
    assert comparison.status_code == 200
    assert comparison.json()["mobile"]["verdict"] in {"a", "b", "too_close"}


def test_readiness_discloses_attention_model(client: TestClient) -> None:
    status = model_status()
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json()["attention_model"] == status
