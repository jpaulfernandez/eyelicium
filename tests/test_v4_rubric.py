from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from thumbnail_signal.v4.config import load_yaml, project_root
from thumbnail_signal.v4.ocr import (
    normalized_tokens,
    ocr_word_count_fit,
    title_nonduplication,
)
from thumbnail_signal.v4.rubric import (
    ReferenceDistributions,
    RubricEngine,
    rank_rubric_candidates,
    signed_percentile,
)
from thumbnail_signal.v4.semantics import SemanticMeasurer, cosine_similarity


def configured_keys() -> list[str]:
    config = load_yaml("config/v4/rubric.yaml")
    return [
        str(subfeature["key"])
        for criterion in config["criteria"].values()
        for subfeature in criterion["subfeatures"]
    ]


def midpoint_engine() -> RubricEngine:
    reference = np.asarray([0, 2, 4, 6, 8, 10], dtype=np.float64)
    references = ReferenceDistributions(
        extra={key: reference for key in configured_keys()}
    )
    return RubricEngine(references=references)


def context_scores() -> dict[str, list[float]]:
    config = load_yaml("config/v4/rubric.yaml")
    return {
        **{key: [10, 40, 60, 90] for key in config["criteria"]},
        "overall": [10, 40, 60, 90],
    }


def compact(result: dict[str, object]) -> dict[str, object]:
    criteria = result["criteria"]
    assert isinstance(criteria, list)
    return {
        "available": result["available"],
        "score": result["score"],
        "score_coverage": result["score_coverage"],
        "band": result["band"],
        "criteria": [[row["key"], row["score"], row["coverage"]] for row in criteria],
    }


def test_signed_percentiles_follow_research_direction() -> None:
    reference = [0.0, 1.0, 2.0, 3.0]
    assert signed_percentile(2.0, reference, "higher") == pytest.approx(62.5)
    assert signed_percentile(2.0, reference, "lower") == pytest.approx(37.5)


def test_rubric_is_deterministic_and_matches_golden() -> None:
    engine = midpoint_engine()
    raw = {key: 5.0 for key in configured_keys()}
    first = engine.score(raw, text_present=True, context_scores=context_scores())
    second = engine.score(raw, text_present=True, context_scores=context_scores())
    expected = json.loads(
        (project_root() / "tests/golden/rubric_midpoint.json").read_text(
            encoding="utf-8"
        )
    )
    assert compact(first) == expected
    assert first == second


def test_score_is_withheld_below_eighty_percent_coverage() -> None:
    engine = midpoint_engine()
    raw = {key: 5.0 for key in configured_keys() if not key.startswith("clip_")}
    result = engine.score(raw, text_present=True)
    assert result["score_coverage"] == pytest.approx(0.71)
    assert result["available"] is False
    assert result["score"] is None
    assert "80%" in result["withheld_reason"]


def test_text_checks_receive_full_credit_when_no_text_is_present() -> None:
    engine = midpoint_engine()
    raw = {
        key: 5.0
        for key in configured_keys()
        if key
        not in {
            "textd_max_height_frac",
            "textd_badge_collision",
            "ocr_word_count_fit",
            "ocr_title_nonduplication",
        }
    }
    result = engine.score(raw, text_present=False)
    readability = result["criteria"][0]
    complementarity = result["criteria"][4]
    text_inputs = [
        row
        for row in [
            *readability["measured_inputs"],
            *complementarity["measured_inputs"],
        ]
        if row["key"].startswith(("textd_", "ocr_"))
    ]
    assert text_inputs
    assert all(row["signed_percentile"] == 100.0 for row in text_inputs)
    assert all(row["credit_source"] == "full_credit_no_text" for row in text_inputs)


def test_candidate_ranking_requires_equal_dimensions_and_coverage() -> None:
    engine = midpoint_engine()
    raw = {key: 5.0 for key in configured_keys()}
    covered = engine.score(raw, text_present=True)
    mismatched = {
        **covered,
        "available_dimensions": covered["available_dimensions"][:-1],
    }
    result = rank_rubric_candidates([covered, mismatched])
    assert result["available"] is False
    assert result["ordering"] == []
    assert "same measured dimensions" in result["reason"]

    uncovered = {**covered, "score": None}
    result = rank_rubric_candidates([covered, uncovered])
    assert result["available"] is False
    assert "80%" in result["reason"]


def test_ocr_normalization_and_nonduplication_are_reproducible() -> None:
    words = normalized_tokens("NEW: Camera, Same Test!")
    assert words == ("new", "camera", "same", "test")
    assert title_nonduplication(words, "Same camera test, new results") == 0.0
    assert title_nonduplication((), "Any title") == 1.0
    assert ocr_word_count_fit(["one", "two", "three", "four", "five"]) == 1.0
    assert ocr_word_count_fit([str(index) for index in range(12)]) == 0.0


class FakeClipEncoder:
    model_id = "test/frozen-clip"
    model_revision = "sha256:test"
    reason = None

    def encode_image(self, _image: np.ndarray) -> np.ndarray:
        return np.asarray([1.0, 0.0], dtype=np.float64)

    def encode_texts(self, texts: list[str]) -> list[np.ndarray]:
        return [
            np.asarray([1.0, float(index % 2)], dtype=np.float64)
            for index, _text in enumerate(texts)
        ]


def test_clip_measurement_parity_uses_the_same_frozen_encoder() -> None:
    measurer = SemanticMeasurer(encoder=FakeClipEncoder())  # type: ignore[arg-type]
    image = np.zeros((24, 24, 3), dtype=np.uint8)
    first = measurer.measure(image, "A shared title", niche="general")
    second = measurer.measure(image, "A shared title", niche="general")
    assert first.values == second.values
    assert first.model_id == "test/frozen-clip"
    assert first.model_revision == "sha256:test"
    assert cosine_similarity(np.asarray([1, 0]), np.asarray([1, 0])) == 1.0


def test_reference_evidence_points_to_frozen_corpus() -> None:
    evidence = ReferenceDistributions().evidence()
    assert (
        evidence["structural_reference"] == "artifacts/diagnostics/structural-cache.npz"
    )
    assert len(str(evidence["structural_reference_sha256"])) == 64
    assert Path(project_root() / evidence["structural_reference"]).exists()

    # Each optional reference is either built and hash-addressed on disk, or
    # absent with a stated reason. It is never silently substituted.
    for key, artifact in (
        ("semantic", "artifacts/v4/semantic-reference.npz"),
        ("ocr", "artifacts/v4/ocr-reference.npz"),
        ("niche_scores", "artifacts/v4/niche-rubric-reference.json"),
    ):
        reference = evidence[f"{key}_reference"]
        if reference is None:
            assert evidence[f"{key}_reference_reason"]
            continue
        assert reference == artifact
        assert len(str(evidence[f"{key}_reference_sha256"])) == 64
        assert Path(project_root() / reference).exists()


def test_niche_quartile_reference_and_band_provenance(tmp_path: Path) -> None:
    niche_path = tmp_path / "niche-rubric-reference.json"
    niche_path.write_text(
        json.dumps(
            {
                "niches": {
                    "general": {"overall": [10, 20, 30, 40]},
                    "tech": {"overall": [50, 60, 70, 80]},
                }
            }
        ),
        encoding="utf-8",
    )
    references = ReferenceDistributions(niche_scores_path=niche_path)
    assert references.niche_context_scores("tech")["overall"] == [50, 60, 70, 80]
    assert references.niche_context_scores("missing")["overall"] == [10, 20, 30, 40]

    engine = midpoint_engine()
    raw = {key: 5.0 for key in configured_keys()}
    result = engine.score(
        raw,
        text_present=True,
        context_scores=context_scores(),
        band_reference="niche_quartiles",
    )
    assert result["band_reference"] == "niche_quartiles"
    assert all(
        criterion["band_reference"] == "niche_quartiles"
        for criterion in result["criteria"]
    )
