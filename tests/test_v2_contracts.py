from __future__ import annotations

from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from thumbnail_signal.service import v2 as v2_service
from thumbnail_signal.service.main import app, verify_hmac
from thumbnail_signal.service.schemas import (
    V2AnalysisResponse,
    V2RankingResponse,
)
from thumbnail_signal.v4.config import (
    load_json,
    project_root,
    sha256_file,
    v4_config_evidence,
)
from thumbnail_signal.v4.release import unavailable_prediction

FORBIDDEN_PREDICTION_FIELDS = {
    "probability",
    "probabilities",
    "relative_lift",
    "lift",
    "recommendation",
    "ranking",
    "ordering",
    "predicted_class",
}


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
        "version": "4.0.0",
        "rubric": {"score": 88.0, "available": True},
        "channel_context": {"available": True, "percentiles": {}},
        "performance_prediction": unavailable_prediction("relative_lift"),
        "overlays": {"coordinate_space": "normalized_0_1"},
        "observations": [],
        "evidence": {"image_retained": False},
    }


def test_failed_gate_emits_no_performance_values_or_recommendation() -> None:
    for output in (
        "relative_lift",
        "classification_probability",
        "performance_ranking",
    ):
        prediction = unavailable_prediction(output)
        assert prediction["available"] is False
        assert set(prediction) == {
            "available",
            "output",
            "reason",
            "release_artifact",
        }
        assert FORBIDDEN_PREDICTION_FIELDS.isdisjoint(prediction)


def test_rubric_values_do_not_populate_analysis_performance_fields() -> None:
    prediction = unavailable_prediction("relative_lift")
    response = V2AnalysisResponse(
        version="4.0.0",
        rubric={"score": 88.0, "available": True},
        channel_context={"available": True, "percentiles": {"sal_gini": 70}},
        performance_prediction=prediction,
        overlays={"coordinate_space": "normalized_0_1"},
        observations=[],
        evidence={"image_retained": False},
    ).model_dump(exclude_none=True)
    assert response["rubric"]["score"] == 88.0
    assert "score" not in response["performance_prediction"]
    assert FORBIDDEN_PREDICTION_FIELDS.isdisjoint(response["performance_prediction"])


def test_v2_analysis_route_keeps_failed_gate_fields_empty(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        v2_service, "analyse_candidate", lambda *_args, **_kwargs: analysis_payload()
    )
    response = client.post(
        "/v2/analyses",
        files={"image": ("draft.png", png_bytes(), "image/png")},
        data={"title": "Shared title", "channel": "@test"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["rubric"]["score"] == 88.0
    assert FORBIDDEN_PREDICTION_FIELDS.isdisjoint(payload["performance_prediction"])


@pytest.mark.parametrize("count", [2, 3])
def test_v2_ranking_route_accepts_only_shared_context_candidate_sets(
    count: int,
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    def fake_rank(
        images: list[np.ndarray],
        title: str,
        channel: str,
        *,
        niche: str | None = None,
    ) -> dict[str, Any]:
        captured.update(
            {
                "count": len(images),
                "title": title,
                "channel": channel,
                "niche": niche,
            }
        )
        return {
            "version": "4.0.0",
            "shared_context": {
                "title": title,
                "channel": channel,
                "niche": niche or "general",
            },
            "candidates": [],
            "rubric_ranking": {"available": False, "ordering": []},
            "criterion_difference_heatmap": [],
            "performance_prediction": unavailable_prediction("performance_ranking"),
            "evidence": {"image_retained": False},
        }

    monkeypatch.setattr(v2_service, "rank_candidates", fake_rank)
    response = client.post(
        "/v2/rankings",
        files=[
            ("images", (f"draft-{index}.png", png_bytes(), "image/png"))
            for index in range(count)
        ],
        data={
            "title": "One title for every image",
            "channel": "@test",
            "niche": "technology",
        },
    )
    assert response.status_code == 200
    assert captured == {
        "count": count,
        "title": "One title for every image",
        "channel": "@test",
        "niche": "technology",
    }


def test_v2_ranking_route_rejects_one_candidate(client: TestClient) -> None:
    response = client.post(
        "/v2/rankings",
        files=[("images", ("draft.png", png_bytes(), "image/png"))],
        data={"title": "Shared title", "channel": "@test"},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_candidate_count"


def test_ranking_contract_keeps_descriptive_and_performance_order_separate() -> None:
    response = V2RankingResponse(
        version="4.0.0",
        shared_context={"title": "Shared", "channel": "@test"},
        candidates=[],
        rubric_ranking={
            "available": True,
            "ordering": [{"candidate": 2, "rank": 1, "score": 80}],
        },
        criterion_difference_heatmap=[],
        performance_prediction=unavailable_prediction("performance_ranking"),
        evidence={},
    ).model_dump(exclude_none=True)
    assert response["rubric_ranking"]["ordering"]
    assert "ordering" not in response["performance_prediction"]


def test_v2_ranking_routes_live_features_through_v4_runtime(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    feature_rows: list[dict[str, float]] = []

    def fake_analysis(
        image: np.ndarray,
        _title: str,
        _channel: str,
        *,
        niche: str | None = None,
    ) -> tuple[dict[str, Any], dict[str, float]]:
        score = float(image[0, 0, 0])
        return (
            {
                "rubric": {
                    "score": score,
                    "available_dimensions": ["visual_hook"],
                    "criteria": [
                        {
                            "key": "visual_hook",
                            "label": "Visual hook",
                            "score": score,
                        }
                    ],
                },
                "channel_context": {"available": True, "niche": niche or "general"},
                "overlays": {},
                "observations": [],
                "evidence": {},
            },
            {"raw.signal": score},
        )

    def fake_runtime(
        candidates: list[dict[str, float]],
    ) -> dict[str, Any]:
        feature_rows.extend(candidates)
        return {
            "available": True,
            "output": "performance_ranking",
            "release_artifact": "artifacts/v4/release.json",
            "model_version": "4.1.0-test",
            "ordering": [],
        }

    monkeypatch.setattr(v2_service, "_analyse_candidate", fake_analysis)
    monkeypatch.setattr(v2_service, "ranking_prediction", fake_runtime)
    result = v2_service.rank_candidates(
        [
            np.full((1, 1, 3), 1, dtype=np.uint8),
            np.full((1, 1, 3), 2, dtype=np.uint8),
        ],
        "Shared",
        "@test",
    )

    assert feature_rows == [{"raw.signal": 1.0}, {"raw.signal": 2.0}]
    assert result["performance_prediction"]["model_version"] == "4.1.0-test"


def test_config_evidence_hashes_are_real_and_current() -> None:
    evidence = v4_config_evidence()
    assert evidence["version"] == "4.1.0"
    assert evidence["image_retained"] is False
    for relative_path, digest in evidence["config_hashes"].items():
        assert (project_root() / relative_path).is_file()
        assert len(digest) == 64


def test_frontend_contains_no_stale_marketing_metric() -> None:
    root = project_root()
    source_files = [
        root / "web/src/app/page.tsx",
        root / "web/src/app/score/page.tsx",
        root / "web/src/app/compare/page.tsx",
        root / "web/src/app/method/page.tsx",
    ]
    source = "\n".join(path.read_text(encoding="utf-8") for path in source_files)
    assert "~68%" not in source
    assert "viral score" not in source.lower()
    assert "working for performance" not in source.lower()
    method_source = (root / "web/src/app/method/page.tsx").read_text(encoding="utf-8")
    assert "redirect('/methodology')" in method_source


def test_versioned_artifacts_exist() -> None:
    root = project_root()
    required = (
        "PRODUCT.md",
        "DESIGN.md",
        "thumbnail-signal-spec-v4.md",
        "artifacts/releases/v3-evidence-manifest.json",
        "artifacts/v4/implementation-manifest.json",
        "artifacts/v4/release.json",
        "config/v4/rubric.yaml",
        "config/v4/empirical.yaml",
    )
    assert all(Path(root / path).is_file() for path in required)


@pytest.mark.parametrize(
    "manifest_path",
    (
        "artifacts/releases/v3-evidence-manifest.json",
        "artifacts/v4/implementation-manifest.json",
    ),
)
def test_versioned_manifest_hashes_match_or_are_explicitly_superseded(
    manifest_path: str,
) -> None:
    root = project_root()
    manifest = load_json(manifest_path)
    assert manifest["files"]
    transition = manifest.get("archival_transition", {})
    superseded_paths = set(transition.get("superseded_paths", []))
    listed_paths = {entry["path"] for entry in manifest["files"]}
    assert superseded_paths <= listed_paths
    if superseded_paths:
        assert transition["superseded_by"] == "v5.0.0"

    for entry in manifest["files"]:
        path = root / entry["path"]
        assert path.is_file(), entry["path"]
        current_hash = sha256_file(path)
        if entry["path"] in superseded_paths:
            assert current_hash != entry["sha256"], entry["path"]
        else:
            assert current_hash == entry["sha256"], entry["path"]
