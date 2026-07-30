from __future__ import annotations

import numpy as np

from thumbnail_signal.v4.ocr import OcrResult
from thumbnail_signal.v4.rubric import RubricMeasurement
from thumbnail_signal.v4.semantics import SemanticResult
from thumbnail_signal.v5.runtime import (
    experimental_model_status,
    predict_experimental_model,
    runtime_bundle,
)


def _measurement(
    *,
    embeddings_available: bool = True,
    detected_text: bool = True,
) -> RubricMeasurement:
    bundle = runtime_bundle()
    raw_values = {
        name.partition(".")[2]: 0.1
        for name in bundle.auxiliary_feature_names
        if not name.startswith("title.")
    }
    raw_values["textd_box_count"] = 1.0 if detected_text else 0.0
    generator = np.random.default_rng(20260727)
    image_embedding = generator.normal(size=512).astype(np.float64)
    title_embedding = generator.normal(size=512).astype(np.float64)
    return RubricMeasurement(
        rubric={},
        raw_values=raw_values,
        semantic=SemanticResult(
            values={
                key: value
                for key, value in raw_values.items()
                if key.startswith("clip_")
            },
            image_embedding=image_embedding if embeddings_available else None,
            title_embedding=title_embedding if embeddings_available else None,
            available=embeddings_available,
            model_id="openai/clip-vit-base-patch32",
            model_revision="test",
            reason=None if embeddings_available else "Frozen CLIP is unavailable.",
        ),
        ocr=OcrResult(
            available=True,
            text="",
            words=(),
            engine="not-required-no-text",
        ),
    )


def test_experimental_bundle_safe_loads_and_reports_readiness() -> None:
    bundle = runtime_bundle()
    status = experimental_model_status()
    assert status["available"] is True
    assert status["version"] == "5.1.0-experimental"
    assert len(bundle.models) == 3
    assert len(bundle.category_order) == 13
    assert bundle.classification_metrics["macro_f1"] > 0.5
    assert bundle.regression_metrics["r2"] < 0.01
    assert {
        "semantic.clip_visual_hook",
        "semantic.clip_niche_similarity",
        "semantic.clip_recent_channel_similarity",
    }.isdisjoint(bundle.auxiliary_feature_names)


def test_runtime_predicts_both_heads_without_changing_the_rubric() -> None:
    result = predict_experimental_model(
        _measurement(),
        "A proposed title for the runtime model",
    )
    assert result["available"] is True
    assert result["rubric_affected"] is False
    assert result["decision_role"] == "research_only"
    suggestions = result["classification"]["suggestions"]
    assert len(suggestions) == 3
    assert suggestions == sorted(
        suggestions,
        key=lambda row: float(row["probability"]),
        reverse=True,
    )
    assert all(0 <= float(row["probability"]) <= 1 for row in suggestions)
    assert result["regression"]["decision_grade"] is False
    assert np.isfinite(result["regression"]["estimate_log_ratio"])
    assert result["feature_coverage"] == 1.0


def test_runtime_withholds_when_required_embeddings_are_unavailable() -> None:
    result = predict_experimental_model(
        _measurement(embeddings_available=False),
        "A proposed title",
    )
    assert result["available"] is False
    assert result["classification"] is None
    assert result["regression"] is None
    assert result["category_fit"]["available"] is False
    assert result["convention_gap"]["available"] is False
    assert "CLIP" in result["category_fit"]["reason"]
    assert "CLIP" in result["convention_gap"]["reason"]
    assert result["rubric_affected"] is False
    assert "CLIP" in result["reason"]


def test_runtime_preserves_training_missingness_when_no_text_is_detected() -> None:
    bundle = runtime_bundle()
    result = predict_experimental_model(
        _measurement(detected_text=False),
        "A proposed title",
    )
    missing_ocr = [
        name for name in bundle.auxiliary_feature_names if name.startswith("ocr.")
    ]
    assert result["available"] is True
    assert result["missing_features"] == missing_ocr
    assert result["feature_coverage"] == round(
        1.0 - len(missing_ocr) / len(bundle.auxiliary_feature_names),
        4,
    )
