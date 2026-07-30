"""Canonical V5 research-backed thumbnail review assembly."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from functools import lru_cache
from typing import Any

import numpy as np

from thumbnail_signal.v4.config import load_yaml, sha256_file
from thumbnail_signal.v4.geometry import extract_overlay_geometry
from thumbnail_signal.v4.rubric import RubricEngine
from thumbnail_signal.v5.category import (
    CategoryReference,
    CategoryResolution,
    category_reference,
    midrank_percentile,
)
from thumbnail_signal.v5.runtime import (
    experimental_model_status,
    predict_experimental_model,
)

CRITERION_VISUAL_EVIDENCE: dict[str, list[str]] = {
    "small_screen_readability": [
        "feed_size_preview",
        "text_boxes",
        "duration_badge",
    ],
    "visual_hierarchy": ["saliency", "focal_region"],
    "subject_separation": ["focal_region", "foreground_background_contrast"],
    "controlled_clutter": ["saliency", "region_density"],
    "title_thumbnail_complementarity": ["recognized_text", "title_terms"],
    "emotional_visual_hook": ["semantic_prompt_evidence"],
    "category_fit": ["category_similarity"],
}

# Observations, not instructions. Each states what was measured and points at
# the image. We have no evidence that moving toward the reference performs
# better, so the interface never tells a creator what to change.
RECOMMENDATIONS: dict[str, tuple[str, str]] = {
    "small_screen_readability": (
        "Readable on a phone",
        (
            "Less of this survives at feed size than most thumbnails we "
            "measured in your category. Look at the small preview above."
        ),
    ),
    "visual_hierarchy": (
        "Where the eye lands",
        (
            "Attention is spread across more areas here than in most of your "
            "category. See the highlighted regions."
        ),
    ),
    "subject_separation": (
        "Subject against background",
        (
            "The subject and its background sit closer in tone and colour "
            "than most in your category."
        ),
    ),
    "controlled_clutter": (
        "How busy it is",
        (
            "This carries more competing detail than most thumbnails we "
            "measured in your category."
        ),
    ),
    "title_thumbnail_complementarity": (
        "Picture next to title",
        (
            "The image repeats more of the title than most in your category. "
            "The recognised text is highlighted."
        ),
    ),
    "emotional_visual_hook": (
        "What is happening",
        (
            "We could not read a specific moment here the way we can in most "
            "of your category."
        ),
    ),
    "category_fit": (
        "Beside similar videos",
        (
            "This sits further from the rest of your category than most "
            "drafts we measured."
        ),
    ),
}


@lru_cache(maxsize=1)
def framework_config() -> dict[str, Any]:
    return load_yaml("config/v5/framework.yaml")


@lru_cache(maxsize=1)
def rubric_config() -> dict[str, Any]:
    return load_yaml(str(framework_config()["rubric"]["source_config"]))


@lru_cache(maxsize=1)
def rubric_engine() -> RubricEngine:
    return RubricEngine(config_path=str(framework_config()["rubric"]["source_config"]))


def _finite_distribution(values: Sequence[float] | None) -> np.ndarray:
    result = np.asarray(values or [], dtype=np.float64)
    return result[np.isfinite(result)]


def _quantile_markers(values: Sequence[float] | None) -> dict[str, float] | None:
    finite = _finite_distribution(values)
    if finite.size < 4:
        return None
    q1, median, q3 = np.percentile(finite, [25, 50, 75])
    return {
        "q1": round(float(q1), 2),
        "median": round(float(median), 2),
        "q3": round(float(q3), 2),
    }


def _band(score: float | None, values: Sequence[float] | None) -> str | None:
    markers = _quantile_markers(values)
    if score is None or markers is None:
        return None
    if score >= markers["q3"]:
        return "strong"
    if score < markers["q1"]:
        return "needs_attention"
    return "mixed"


def _status_label(band: str | None, reference_label: str) -> str:
    if band == "strong":
        return f"Stronger {reference_label} range"
    if band == "mixed":
        return f"Typical {reference_label} range"
    if band == "needs_attention":
        return f"Worth another look for {reference_label}"
    return "Review incomplete"


def _framework_reference(resolution: CategoryResolution) -> dict[str, Any]:
    return {
        "type": "category",
        "label": resolution.reference_label,
        "rows": resolution.reference_rows,
        "channels": resolution.reference_channels,
        "category": resolution.reference_category,
    }


def _criterion_rows(
    rubric: dict[str, Any],
    reference_scores: Mapping[str, Sequence[float]],
    reference_label: str,
) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for criterion in rubric["criteria"]:
        row = dict(criterion)
        key = str(row["key"])
        score = row.get("score")
        values = reference_scores.get(key)
        markers = _quantile_markers(values)
        band = _band(float(score) if score is not None else None, values)
        percentile = (
            round(midrank_percentile(float(score), values), 1)
            if score is not None and values
            else None
        )
        row.update(
            {
                "band": band,
                "status": _status_label(band, reference_label),
                "reference": {
                    "label": reference_label,
                    "rows": len(values or []),
                    "q1": markers["q1"] if markers else None,
                    "median": markers["median"] if markers else None,
                    "q3": markers["q3"] if markers else None,
                    "percentile": percentile,
                },
                "visual_evidence": CRITERION_VISUAL_EVIDENCE.get(key, []),
                "text_description": (
                    f"{row['label']}: {score:.0f} out of 100, {percentile:.0f}th "
                    f"framework percentile within {reference_label}, with "
                    f"{float(row['coverage']):.0%} measurement coverage."
                    if score is not None and percentile is not None
                    else (
                        f"{row['label']}: incomplete, with "
                        f"{float(row['coverage']):.0%} measurement coverage."
                    )
                ),
            }
        )
        result.append(row)
    return result


def _recommendations(criteria: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ranked = sorted(
        (row for row in criteria if row.get("score") is not None),
        key=lambda row: (
            0 if row.get("band") == "needs_attention" else 1,
            0 if row.get("band") == "mixed" else 1,
            float(row["score"]),
        ),
    )
    actions: list[dict[str, Any]] = []
    for row in ranked[:3]:
        key = str(row["key"])
        title, direction = RECOMMENDATIONS[key]
        actions.append(
            {
                "criterion": key,
                "title": title,
                "direction": direction,
                "evidence_target": f"criterion-{key}",
                "visual_evidence": row.get("visual_evidence", []),
            }
        )
    return actions


def _counts(percentile: float | None) -> dict[str, Any] | None:
    """Turn a percentile into the count phrasing the interface actually shows.

    "1.3rd percentile" means nothing to a creator. "99 in 100 sit closer to the
    middle" does.
    """
    if percentile is None:
        return None
    above = round(100.0 - float(percentile))
    return {
        "per_hundred_more_typical": max(0, min(100, above)),
        "per_hundred_less_typical": max(0, min(100, 100 - above)),
        "percentile": round(float(percentile), 1),
    }


def _typicality(percentile: float | None) -> str:
    if percentile is None:
        return "unknown"
    if percentile <= 25.0 or percentile >= 75.0:
        return "unusual"
    return "typical"


# The two references can disagree, and the disagreement is the useful signal.
QUADRANT_COPY: dict[tuple[str, str], str] = {
    ("typical", "typical"): (
        "This is close to your usual work, and its design-check result sits "
        "in the middle range for {category} thumbnails."
    ),
    ("unusual", "typical"): (
        "This is a new look for you, while its design-check result still sits "
        "in the middle range for {category} thumbnails."
    ),
    ("typical", "unusual"): (
        "This is close to your usual work, while its design-check result sits "
        "outside the middle range for {category} thumbnails."
    ),
    ("unusual", "unusual"): (
        "This is new for you, and its design-check result sits outside the "
        "middle range for {category} thumbnails."
    ),
}


def _verdict(
    category_label: str,
    category_percentile: float | None,
    channel_percentile: float | None,
) -> dict[str, Any]:
    """One plain sentence, built from the two typicality readings."""
    category_state = _typicality(category_percentile)
    channel_state = _typicality(channel_percentile)
    if category_state == "unknown":
        headline = (
            f"We could not complete the design comparison with {category_label} "
            "thumbnails."
        )
    elif channel_state == "unknown":
        headline = (
            f"This design-check result sits in the middle range for "
            f"{category_label} thumbnails."
            if category_state == "typical"
            else (
                f"This design-check result sits outside the middle range for "
                f"{category_label} thumbnails."
            )
        )
    else:
        headline = QUADRANT_COPY[(channel_state, category_state)].format(
            category=category_label
        )
    return {
        "headline": headline,
        "category_state": category_state,
        "channel_state": channel_state,
        "limitation": (
            "Being usual or unusual is not the same as being good. We measure "
            "what is there; the creative call is yours."
        ),
    }


def _technical(
    experimental: Mapping[str, Any],
    rubric: Mapping[str, Any],
    coverage: float,
) -> dict[str, Any]:
    """Everything the default view hides, for the measurements toggle.

    Nothing here is new computation. It is the same run, reported with its
    method, its uncertainty, and its provenance attached.
    """
    classification = dict(experimental.get("classification") or {})
    regression = dict(experimental.get("regression") or {})
    gap = dict(experimental.get("convention_gap") or {})
    fit = dict(experimental.get("category_fit") or {})
    return {
        "available": bool(experimental.get("available")),
        "model_version": experimental.get("version"),
        "classification": {
            "task": "13-class official YouTube category, supervised",
            "held_out_macro_f1": classification.get("macro_f1"),
            "held_out_balanced_accuracy": classification.get("balanced_accuracy"),
            "macro_f1_interval_95": classification.get("interval"),
            "calibration_temperature": classification.get("calibration_temperature"),
            "expected_calibration_error": classification.get(
                "expected_calibration_error"
            ),
            "class_probabilities": classification.get("suggestions"),
            "category_fit_mass": fit.get("fit_mass"),
            "category_mixture": fit.get("typical_official_categories"),
        },
        "convention_gap": {
            "task": "title evidence to measured visual structure, supervised",
            "image_embedding_used": gap.get("image_embedding_used"),
            "best_held_out_r2": (gap.get("validation") or {}).get("best_r2"),
            "median_held_out_r2": (gap.get("validation") or {}).get("median_r2"),
            "best_target_interval_95": (gap.get("validation") or {}).get("interval"),
            "rows": gap.get("rows"),
        },
        "performance_regression": {
            "task": "channel-normalised view residual, supervised",
            "held_out_r2": (regression.get("validation") or {}).get("r2"),
            "interval_95": (regression.get("validation") or {}).get("interval"),
            "spearman": (regression.get("validation") or {}).get("spearman"),
            "pairwise_accuracy": (regression.get("validation") or {}).get(
                "pairwise_accuracy"
            ),
            "decision_grade": regression.get("decision_grade"),
            "finding": (
                "Reported as a negative result. The interval includes zero, so "
                "this target is not learnable from the thumbnail and title."
            ),
        },
        "rubric": {
            "note": (
                "The seven-criterion score is a fixed weighted formula, not a "
                "learned model. Weights are configuration, not coefficients."
            ),
            "version": rubric.get("version"),
            "score_coverage": coverage,
            "minimum_score_coverage": rubric.get("minimum_score_coverage"),
        },
        "interval_method": (
            "Channel-clustered bootstrap. Rows within a channel are correlated, "
            "so the effective sample size is the channel count."
        ),
        "artifacts": experimental.get("artifacts"),
    }


def _summary(
    band: str,
    resolution: CategoryResolution,
    reference: Mapping[str, Any],
) -> dict[str, str]:
    copy = framework_config()["summary_copy"][band]
    reference_name = (
        "general thumbnail"
        if reference.get("category") == "general"
        else str(reference["label"])
    )
    return {
        "state": band,
        "headline": str(copy["headline"]).format(
            category=resolution.requested_label,
            reference=reference_name,
        ),
        "explanation": str(copy["explanation"]).format(
            category=resolution.requested_label,
            reference=reference_name,
        ),
        "limitation": str(copy["limitation"]),
    }


def _evidence(
    *,
    reference: CategoryReference,
    resolution: CategoryResolution,
    coverage: float,
) -> dict[str, Any]:
    config = framework_config()
    rubric_path = str(config["rubric"]["source_config"])
    distribution_path = str(config["category_reference"]["distribution_artifact"])
    artifact_ids = {
        "framework_config": {
            "path": "config/v5/framework.yaml",
            "sha256": sha256_file("config/v5/framework.yaml"),
        },
        "rubric_config": {
            "path": rubric_path,
            "sha256": sha256_file(rubric_path),
        },
        "category_reference": {
            "path": str(config["category_reference"]["artifact"]),
            "sha256": reference.artifact_sha256,
        },
        "category_distribution": {
            "path": distribution_path,
            "sha256": sha256_file(distribution_path),
        },
    }
    return {
        "framework_version": str(config["version"]),
        "rubric_version": str(rubric_config()["version"]),
        "category_reference_version": reference.artifact_version,
        "reference_rows": resolution.reference_rows,
        "reference_channels": resolution.reference_channels,
        "measurement_coverage": round(coverage, 4),
        "fallback_reason": resolution.fallback_reason,
        "execution": dict(config["execution"]),
        "weight_policy": dict(rubric_config()["weight_policy"]),
        "artifact_ids": artifact_ids,
        "image_retention_policy": str(config["privacy"]["policy"]),
        "image_retained": False,
        "performance_labels_used": False,
    }


def version_contract() -> dict[str, Any]:
    references = category_reference()
    config = framework_config()
    return {
        "version": str(config["version"]),
        "status": str(config["status"]),
        "label": str(config["label"]),
        "execution": dict(config["execution"]),
        "category_reference_version": references.artifact_version,
        "reference_thumbnails": references.thumbnail_count,
        "category_count": references.category_count,
        "experimental_model": experimental_model_status(),
    }


def semantic_model_status() -> dict[str, Any]:
    """Return readiness for the semantic model required by three V5 checks."""
    encoder = rubric_engine().semantic_measurer.encoder
    reason = encoder.reason
    return {
        "available": reason is None,
        "model_id": encoder.model_id,
        "revision": encoder.model_revision,
        "reason": reason,
    }


def analyse_candidate(
    image_bgr: np.ndarray,
    title: str,
    category: str,
) -> dict[str, Any]:
    """Build the fixed V5 review plus a separately labelled research model check."""
    references = category_reference()
    resolution = references.resolve(category)
    reference_scores = resolution.distributions
    reference = _framework_reference(resolution)
    measurement = rubric_engine().measure(
        image_bgr,
        title,
        niche=references.prompt_key(resolution.requested_category),
        recent_channel_embeddings=[],
        context_scores=reference_scores,
        band_reference="category",
    )
    rubric = measurement.rubric
    overall_score = rubric.get("score")
    framework_band = (
        _band(
            float(overall_score) if overall_score is not None else None,
            reference_scores.get("overall"),
        )
        if rubric.get("available")
        else None
    )
    state = framework_band or "unavailable"
    criteria = _criterion_rows(
        rubric,
        reference_scores,
        str(reference["label"]),
    )
    category_score_values = resolution.distributions.get("overall", [])
    category_percentile = (
        round(midrank_percentile(float(overall_score), category_score_values), 1)
        if overall_score is not None and category_score_values
        else None
    )
    category_counts = _counts(category_percentile)
    unusual = category_percentile is not None and (
        category_percentile <= 1.0 or category_percentile >= 99.0
    )
    overlays = extract_overlay_geometry(image_bgr)
    overlays["criterion_map"] = CRITERION_VISUAL_EVIDENCE
    coverage = float(rubric.get("score_coverage", 0.0))
    experimental_model = predict_experimental_model(
        measurement,
        title,
        resolution.requested_category,
    )
    verdict = _verdict(resolution.requested_label, category_percentile, None)
    report = {
        "verdict": verdict,
        "category_typicality": {
            "label": resolution.reference_label,
            "counts": category_counts,
            "state": verdict["category_state"],
            "reference_rows": resolution.reference_rows,
            "reference_channels": resolution.reference_channels,
            "fallback_used": resolution.fallback_used,
            "sentence": (
                (
                    f"This design-check result is higher than about "
                    f"{category_counts['per_hundred_less_typical']} in 100 "
                    f"{resolution.reference_label} thumbnails we measured."
                )
                if category_counts is not None
                else None
            ),
        },
        "channel_typicality": None,
        "convention_gap": experimental_model.get("convention_gap"),
        "category_fit": experimental_model.get("category_fit"),
        "checks": criteria,
        "observations": _recommendations(criteria),
    }

    return {
        "version": str(framework_config()["version"]),
        "report": report,
        "technical": _technical(experimental_model, rubric, coverage),
        "summary": _summary(state, resolution, reference),
        "framework": {
            "version": str(framework_config()["version"]),
            "source_rubric_version": str(rubric["version"]),
            "score": overall_score,
            "coverage": coverage,
            "minimum_coverage": float(rubric["minimum_score_coverage"]),
            "band": state,
            "available": bool(rubric["available"]),
            "withheld_reason": rubric.get("withheld_reason"),
            "reference": reference,
            "criteria": criteria,
            "unusual_candidate": unusual,
            "recognition": rubric.get("recognition"),
            "semantic_model": rubric.get("semantic_model"),
        },
        "category_context": {
            "requested_category": resolution.requested_category,
            "requested_label": resolution.requested_label,
            "reference_category": resolution.reference_category,
            "reference_label": resolution.reference_label,
            "fallback_used": resolution.fallback_used,
            "fallback_reason": resolution.fallback_reason,
            "percentile": category_percentile,
            "reference_rows": resolution.reference_rows,
            "reference_channels": resolution.reference_channels,
        },
        "experimental_model": experimental_model,
        "recommendations": _recommendations(criteria),
        "overlays": overlays,
        "evidence": _evidence(
            reference=references,
            resolution=resolution,
            coverage=coverage,
        ),
    }
