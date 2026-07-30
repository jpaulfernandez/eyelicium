"""V5 category-aware analysis assembly, independent of FastAPI transport."""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from functools import lru_cache
from typing import Any

import numpy as np

from thumbnail_signal.service import channel as channel_service
from thumbnail_signal.service.channel_v4 import analyse_channel_v4
from thumbnail_signal.v4.config import (
    load_yaml,
    resolve_project_path,
    sha256_file,
)
from thumbnail_signal.v4.geometry import extract_overlay_geometry
from thumbnail_signal.v4.inference import (
    V4InferenceError,
    candidate_feature_values,
    candidate_prediction,
    released_bundle,
)
from thumbnail_signal.v4.rubric import RubricEngine
from thumbnail_signal.v5.category import (
    CategoryReference,
    CategoryResolution,
    V5ArtifactError,
    category_reference,
    midrank_percentile,
)

V5_RELEASE_SCHEMA = "thumbnail-signal-v5-release-v1"
PUBLIC_VIEW_CAVEAT = (
    "This estimate uses public views as an associational proxy. It is not private "
    "CTR, a causal effect, or a guarantee of video performance."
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
    "channel_niche_fit": ["category_similarity", "recent_channel_similarity"],
}

RECOMMENDATIONS: dict[str, tuple[str, str]] = {
    "small_screen_readability": (
        "Check feed-size readability",
        "Check whether the main text and details are still readable at feed size.",
    ),
    "visual_hierarchy": (
        "Clarify the first focal point",
        "The frame has competing regions. Confirm that the most important subject is still obvious.",
    ),
    "subject_separation": (
        "Review subject separation",
        "Consider creating more separation between the main subject and the background.",
    ),
    "controlled_clutter": (
        "Review competing detail",
        "Consider reducing details that compete with the main subject or message.",
    ),
    "title_thumbnail_complementarity": (
        "Check title repetition",
        "The thumbnail repeats much of the title. Consider letting the image add a different piece of information.",
    ),
    "emotional_visual_hook": (
        "Make the visual event specific",
        "Confirm that the image communicates a specific reveal, contrast, obstacle, or outcome.",
    ),
    "channel_niche_fit": (
        "Review category fit",
        "Compare this draft with nearby category examples without copying their visual style.",
    ),
}


@lru_cache(maxsize=1)
def rubric_engine() -> RubricEngine:
    return RubricEngine()


@lru_cache(maxsize=1)
def _framework_config() -> dict[str, Any]:
    return load_yaml("config/v5/framework.yaml")


@lru_cache(maxsize=1)
def _empirical_config() -> dict[str, Any]:
    return load_yaml("config/v5/empirical.yaml")


@lru_cache(maxsize=1)
def _release_artifact() -> dict[str, Any]:
    path = resolve_project_path(
        str(_empirical_config()["cold_start"]["release_artifact"])
    )
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise V5ArtifactError("The V5 release artifact could not be verified.") from exc
    if (
        not isinstance(payload, dict)
        or payload.get("schema_version") != V5_RELEASE_SCHEMA
        or str(payload.get("version")) != str(_empirical_config()["version"])
    ):
        raise V5ArtifactError("The V5 release artifact schema or version is invalid.")
    return payload


def _finite_distribution(
    values: Sequence[float] | None,
) -> np.ndarray:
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
        return f"Strong for {reference_label}"
    if band == "mixed":
        return f"Within the typical {reference_label} range"
    if band == "needs_attention":
        return f"Worth another look for {reference_label}"
    return "Review incomplete"


def _framework_reference(
    resolution: CategoryResolution,
    profile: dict[str, Any] | None,
) -> tuple[dict[str, list[float]], dict[str, Any]]:
    config = _framework_config()
    minimum_uploads = int(
        config["legacy_channel_reference"]["minimum_measured_uploads"]
    )
    channel_scores = profile.get("_criterion_score_references", {}) if profile else {}
    channel_rows = int(
        profile.get("channel_context", {}).get("reference_uploads", 0) if profile else 0
    )
    if (
        profile is not None
        and channel_rows >= minimum_uploads
        and isinstance(channel_scores, dict)
        and len(channel_scores.get("overall", [])) >= minimum_uploads
    ):
        channel_title = str(profile.get("channel", {}).get("title") or "channel")
        return channel_scores, {
            "type": "recent_channel",
            "label": f"recent {channel_title} thumbnails",
            "rows": channel_rows,
            "channels": 1,
            "category": resolution.requested_category,
        }
    return resolution.distributions, {
        "type": "category",
        "label": resolution.reference_label,
        "rows": resolution.reference_rows,
        "channels": resolution.reference_channels,
        "category": resolution.reference_category,
    }


def _try_profile(
    channel: str | None,
    *,
    engine: RubricEngine,
) -> tuple[dict[str, Any] | None, str | None]:
    if not channel or not channel.strip():
        return None, None
    try:
        return analyse_channel_v4(channel.strip(), rubric_engine=engine), None
    except (channel_service.ChannelNotFound, channel_service.ChannelUnavailable) as exc:
        return None, str(exc)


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
                    f"percentile within {reference_label}, with "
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


def _summary(
    band: str,
    resolution: CategoryResolution,
    reference: Mapping[str, Any],
) -> dict[str, str]:
    copy = _framework_config()["summary_copy"][band]
    reference_name = (
        "general thumbnail"
        if reference.get("category") == "general"
        else (
            "recent channel"
            if reference.get("type") == "recent_channel"
            else str(reference["label"])
        )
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


def _cold_start_prediction() -> dict[str, Any]:
    release = _release_artifact()
    state = release["outputs"]["cold_start_performance"]
    return {
        "available": False,
        "mode": "cold_start",
        "headline": "No cold-start performance estimate is available",
        "reason": str(state["reason"]),
        "relative_lift": None,
        "class_probabilities": None,
        "earlier_uploads_used": 0,
        "model_version": None,
        "release_artifact": str(_empirical_config()["cold_start"]["release_artifact"]),
        "release_gate_passed": bool(state["gate_passed"]),
        "caveat": PUBLIC_VIEW_CAVEAT,
    }


def _lift_interval(relative_lift_value: float) -> dict[str, Any]:
    bundle = released_bundle()
    if bundle.calibration_residuals.size < 4:
        raise V4InferenceError("The released model has no interval calibration.")
    predicted_y = math.log1p(relative_lift_value)
    lower_residual, upper_residual = np.quantile(
        bundle.calibration_residuals, [0.1, 0.9]
    )
    return {
        "point": float(relative_lift_value),
        "interval": [
            float(math.exp(predicted_y + lower_residual) - 1.0),
            float(math.exp(predicted_y + upper_residual) - 1.0),
        ],
        "confidence": 0.80,
    }


def _personalized_prediction(
    *,
    measurement: Any,
    profile: dict[str, Any] | None,
    profile_reason: str | None,
    category: str,
) -> dict[str, Any]:
    release = _release_artifact()
    release_state = release["outputs"]["personalized_performance"]
    release_path = str(_empirical_config()["personalized"]["source_release"])
    if profile is None:
        return {
            "available": False,
            "mode": "personalized",
            "headline": "No personalized estimate is available",
            "reason": profile_reason or "The channel context could not be built.",
            "relative_lift": None,
            "class_probabilities": None,
            "earlier_uploads_used": 0,
            "model_version": str(release_state.get("source_model_version") or ""),
            "release_artifact": release_path,
            "release_gate_passed": bool(release_state["gate_passed"]),
            "caveat": PUBLIC_VIEW_CAVEAT,
        }

    context = profile.get("_prediction_context", {})
    reference_uploads = int(
        profile.get("channel_context", {}).get("reference_uploads", 0)
    )
    prediction_features = candidate_feature_values(
        raw_values=measurement.raw_values,
        rubric=measurement.rubric,
        image_embedding=measurement.semantic.image_embedding,
        title_embedding=measurement.semantic.title_embedding,
        context={
            **context,
            "reference_uploads": reference_uploads,
            "category": category,
            "niche": category,
        },
        prior_performance_values=profile.get("_prior_performance_values", []),
        raw_reference_values=profile.get("_prediction_raw_references", {}),
    )
    prediction = candidate_prediction(
        prediction_features,
        prediction_horizon_days=context.get("prediction_horizon_days"),
    )
    if not prediction.get("available"):
        return {
            "available": False,
            "mode": "personalized",
            "headline": "No personalized estimate is available",
            "reason": str(
                prediction.get("reason")
                or "The released contextual model could not serve this request."
            ),
            "relative_lift": None,
            "class_probabilities": None,
            "earlier_uploads_used": reference_uploads,
            "model_version": str(release_state.get("source_model_version") or ""),
            "release_artifact": release_path,
            "release_gate_passed": bool(release_state["gate_passed"]),
            "caveat": PUBLIC_VIEW_CAVEAT,
        }

    relative_lift_value = prediction.get("relative_lift")
    probabilities = prediction.get("probabilities")
    if relative_lift_value is None or not isinstance(probabilities, Mapping):
        return {
            "available": False,
            "mode": "personalized",
            "headline": "No personalized estimate is available",
            "reason": "The released contextual model returned an incomplete output.",
            "relative_lift": None,
            "class_probabilities": None,
            "earlier_uploads_used": reference_uploads,
            "model_version": str(prediction.get("model_version") or ""),
            "release_artifact": release_path,
            "release_gate_passed": bool(release_state["gate_passed"]),
            "caveat": PUBLIC_VIEW_CAVEAT,
        }
    try:
        interval = _lift_interval(float(relative_lift_value))
    except (V4InferenceError, ValueError, OverflowError) as exc:
        return {
            "available": False,
            "mode": "personalized",
            "headline": "No personalized estimate is available",
            "reason": f"The released contextual interval could not be verified. {exc}",
            "relative_lift": None,
            "class_probabilities": None,
            "earlier_uploads_used": reference_uploads,
            "model_version": str(prediction.get("model_version") or ""),
            "release_artifact": release_path,
            "release_gate_passed": bool(release_state["gate_passed"]),
            "caveat": PUBLIC_VIEW_CAVEAT,
        }

    predicted_class = str(prediction.get("predicted_class") or "neutral")
    headline = {
        "outperform": "The model leans above your channel's usual range",
        "neutral": "The model places this near your channel's usual range",
        "underperform": "The model leans below your channel's usual range",
    }.get(predicted_class, "The model places this near your channel's usual range")
    return {
        "available": True,
        "mode": "personalized",
        "headline": headline,
        "reason": None,
        "relative_lift": interval,
        "class_probabilities": {
            "below_usual": float(probabilities["underperform"]),
            "near_usual": float(probabilities["neutral"]),
            "above_usual": float(probabilities["outperform"]),
        },
        "predicted_class": {
            "underperform": "below_usual",
            "neutral": "near_usual",
            "outperform": "above_usual",
        }.get(predicted_class, "near_usual"),
        "feature_coverage": float(prediction.get("feature_coverage", 0.0)),
        "earlier_uploads_used": reference_uploads,
        "model_version": str(prediction["model_version"]),
        "release_artifact": release_path,
        "release_gate_passed": bool(release_state["gate_passed"]),
        "caveat": PUBLIC_VIEW_CAVEAT,
    }


def _evidence(
    *,
    reference: CategoryReference,
    resolution: CategoryResolution,
    coverage: float,
    performance: Mapping[str, Any],
) -> dict[str, Any]:
    config = _framework_config()
    empirical = _empirical_config()
    release = _release_artifact()
    release_path = str(empirical["cold_start"]["release_artifact"])
    artifact_ids = {
        "framework_config": {
            "path": "config/v5/framework.yaml",
            "sha256": sha256_file("config/v5/framework.yaml"),
        },
        "empirical_config": {
            "path": "config/v5/empirical.yaml",
            "sha256": sha256_file("config/v5/empirical.yaml"),
        },
        "category_reference": {
            "path": str(config["category_reference"]["artifact"]),
            "sha256": reference.artifact_sha256,
        },
        "framework_distribution": {
            "path": str(config["category_reference"]["distribution_artifact"]),
            "sha256": sha256_file(
                str(config["category_reference"]["distribution_artifact"])
            ),
        },
        "release": {
            "path": release_path,
            "sha256": sha256_file(release_path),
        },
    }
    return {
        "framework_version": str(config["version"]),
        "category_reference_version": reference.artifact_version,
        "model_version": performance.get("model_version"),
        "reference_rows": resolution.reference_rows,
        "reference_channels": resolution.reference_channels,
        "measurement_coverage": round(coverage, 4),
        "fallback_reason": resolution.fallback_reason,
        "release_gate_state": {
            "cold_start": release["outputs"]["cold_start_performance"],
            "personalized": release["outputs"]["personalized_performance"],
        },
        "artifact_ids": artifact_ids,
        "image_retention_policy": str(config["privacy"]["policy"]),
        "image_retained": False,
        "public_views_are_associational": True,
    }


def analyse_candidate(
    image_bgr: np.ndarray,
    title: str,
    category: str,
    *,
    channel: str | None = None,
) -> dict[str, Any]:
    """Build one V5 review without retaining the uploaded image."""
    references = category_reference()
    resolution = references.resolve(category)
    engine = rubric_engine()
    profile, profile_reason = _try_profile(channel, engine=engine)
    framework_scores, framework_reference = _framework_reference(resolution, profile)
    recent_embeddings = profile.get("_recent_channel_embeddings", []) if profile else []
    measurement = engine.measure(
        image_bgr,
        title,
        niche=references.prompt_key(resolution.requested_category),
        recent_channel_embeddings=recent_embeddings,
        context_scores=framework_scores,
        band_reference=str(framework_reference["type"]),
    )
    rubric = measurement.rubric
    overall_score = rubric.get("score")
    framework_band = (
        _band(
            float(overall_score) if overall_score is not None else None,
            framework_scores.get("overall"),
        )
        if rubric.get("available")
        else None
    )
    state = framework_band or "unavailable"
    criteria = _criterion_rows(
        rubric,
        framework_scores,
        str(framework_reference["label"]),
    )

    category_score_values = resolution.distributions.get("overall", [])
    category_percentile = (
        round(midrank_percentile(float(overall_score), category_score_values), 1)
        if overall_score is not None and category_score_values
        else None
    )
    unusual = category_percentile is not None and (
        category_percentile <= 1.0 or category_percentile >= 99.0
    )

    performance = (
        _personalized_prediction(
            measurement=measurement,
            profile=profile,
            profile_reason=profile_reason,
            category=resolution.requested_category,
        )
        if channel and channel.strip()
        else _cold_start_prediction()
    )
    overlays = extract_overlay_geometry(image_bgr)
    overlays["criterion_map"] = CRITERION_VISUAL_EVIDENCE
    coverage = float(rubric.get("score_coverage", 0.0))

    return {
        "version": str(_framework_config()["version"]),
        "summary": _summary(state, resolution, framework_reference),
        "framework": {
            "version": str(_framework_config()["version"]),
            "source_rubric_version": str(rubric["version"]),
            "score": overall_score,
            "coverage": coverage,
            "minimum_coverage": float(rubric["minimum_score_coverage"]),
            "band": state,
            "available": bool(rubric["available"]),
            "withheld_reason": rubric.get("withheld_reason"),
            "reference": framework_reference,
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
        "performance_prediction": performance,
        "recommendations": _recommendations(criteria),
        "overlays": overlays,
        "evidence": _evidence(
            reference=references,
            resolution=resolution,
            coverage=coverage,
            performance=performance,
        ),
    }
