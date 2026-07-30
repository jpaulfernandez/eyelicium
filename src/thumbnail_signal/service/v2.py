"""Measurement-first v2 response assembly, independent of FastAPI transport."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

import numpy as np

from thumbnail_signal.service import channel as v3_channel
from thumbnail_signal.service.channel_v4 import analyse_channel_v4
from thumbnail_signal.v4.config import v4_config_evidence
from thumbnail_signal.v4.geometry import extract_overlay_geometry
from thumbnail_signal.v4.inference import (
    candidate_feature_values,
    candidate_prediction,
    ranking_prediction,
)
from thumbnail_signal.v4.rubric import (
    RubricEngine,
    criterion_difference_heatmap,
    rank_rubric_candidates,
)


@lru_cache(maxsize=1)
def rubric_engine() -> RubricEngine:
    return RubricEngine()


def public_profile(channel: str) -> dict[str, Any]:
    profile = analyse_channel_v4(channel, rubric_engine=rubric_engine())
    return {key: value for key, value in profile.items() if not key.startswith("_")}


def _raw_percentiles(
    values: dict[str, float], references: dict[str, list[float]]
) -> dict[str, float]:
    result = {}
    for key, value in values.items():
        reference = np.asarray(references.get(key, []), dtype=np.float64)
        reference = reference[np.isfinite(reference)]
        if reference.size < 2:
            continue
        ordered = np.sort(reference)
        left = np.searchsorted(ordered, value, side="left")
        right = np.searchsorted(ordered, value, side="right")
        result[key] = round(100.0 * float(left + right) / (2.0 * len(ordered)), 1)
    return result


def _observations(rubric: dict[str, Any], raw_values: dict[str, float]) -> list[str]:
    observations: list[str] = []
    if not rubric["available"]:
        observations.append(str(rubric["withheld_reason"]))
    badge_collision = raw_values.get("textd_badge_collision", 0.0)
    if badge_collision > 0:
        observations.append(
            "Detected on-image text overlaps the duration-badge region."
        )
    scored = [
        criterion
        for criterion in rubric["criteria"]
        if criterion.get("score") is not None
    ]
    for criterion in sorted(scored, key=lambda row: float(row["score"])):
        if len(observations) >= 3:
            break
        direction = criterion["corpus_direction"]
        suffix = (
            " The historical corpus disagreed with this research direction."
            if direction == "disagreed"
            else ""
        )
        observations.append(
            f"{criterion['label']} is the lowest measured rubric dimension "
            f"at {criterion['score']:.0f}.{suffix}"
        )
    return observations[:3]


def _analyse_candidate(
    image_bgr: np.ndarray,
    title: str,
    channel: str,
    *,
    niche: str | None = None,
) -> tuple[dict[str, Any], dict[str, float]]:
    profile: dict[str, Any] | None = None
    context_reason: str | None = None
    try:
        profile = analyse_channel_v4(channel, rubric_engine=rubric_engine())
    except (v3_channel.ChannelNotFound, v3_channel.ChannelUnavailable) as exc:
        context_reason = str(exc)

    recent_embeddings = profile.get("_recent_channel_embeddings", []) if profile else []
    selected_niche = niche or (profile.get("niche") if profile else None) or "general"
    channel_scores = profile.get("_criterion_score_references", {}) if profile else {}
    niche_scores = rubric_engine().references.niche_context_scores(selected_niche)
    context_scores = channel_scores or niche_scores
    band_reference = (
        "channel_quartiles"
        if channel_scores
        else "niche_quartiles"
        if niche_scores
        else None
    )
    measurement = rubric_engine().measure(
        image_bgr,
        title,
        niche=selected_niche,
        recent_channel_embeddings=recent_embeddings,
        context_scores=context_scores,
        band_reference=band_reference,
    )
    raw_references = profile.get("_raw_feature_references", {}) if profile else {}
    prediction_raw_references = (
        profile.get("_prediction_raw_references", {}) if profile else {}
    )
    channel_percentiles = _raw_percentiles(measurement.raw_values, raw_references)
    channel_context = {
        "available": bool(profile and raw_references),
        "channel": channel,
        "niche": selected_niche,
        "reference_uploads": (
            profile.get("channel_context", {}).get("reference_uploads", 0)
            if profile
            else 0
        ),
        "percentiles": channel_percentiles,
        "reason": context_reason,
    }
    prediction_context = profile.get("_prediction_context", {}) if profile else {}
    prediction_features = candidate_feature_values(
        raw_values=measurement.raw_values,
        rubric=measurement.rubric,
        image_embedding=measurement.semantic.image_embedding,
        title_embedding=measurement.semantic.title_embedding,
        context={
            **prediction_context,
            "reference_uploads": channel_context["reference_uploads"],
            "niche": selected_niche,
        },
        prior_performance_values=(
            profile.get("_prior_performance_values", []) if profile else []
        ),
        raw_reference_values=prediction_raw_references,
    )
    result = {
        "version": "4.1.0",
        "rubric": measurement.rubric,
        "channel_context": channel_context,
        "performance_prediction": candidate_prediction(
            prediction_features,
            prediction_horizon_days=prediction_context.get("prediction_horizon_days"),
        ),
        "overlays": extract_overlay_geometry(image_bgr),
        "observations": _observations(measurement.rubric, measurement.raw_values),
        "evidence": {
            **v4_config_evidence(),
            "rubric_reference": measurement.rubric["reference"],
            "public_views_are_associational": True,
            "image_retained": False,
        },
    }
    return result, prediction_features


def analyse_candidate(
    image_bgr: np.ndarray,
    title: str,
    channel: str,
    *,
    niche: str | None = None,
) -> dict[str, Any]:
    result, _prediction_features = _analyse_candidate(
        image_bgr,
        title,
        channel,
        niche=niche,
    )
    return result


def rank_candidates(
    images: list[np.ndarray],
    title: str,
    channel: str,
    *,
    niche: str | None = None,
) -> dict[str, Any]:
    if len(images) not in {2, 3}:
        raise ValueError("Rankings require two or three images.")
    analysed = [
        _analyse_candidate(image, title, channel, niche=niche) for image in images
    ]
    analyses = [result for result, _features in analysed]
    prediction_features = [features for _result, features in analysed]
    rubrics = [analysis["rubric"] for analysis in analyses]
    return {
        "version": "4.1.0",
        "shared_context": {
            "title": title,
            "channel": channel,
            "niche": niche or analyses[0]["channel_context"]["niche"],
        },
        "candidates": [
            {
                "candidate": index + 1,
                "rubric": analysis["rubric"],
                "channel_context": analysis["channel_context"],
                "overlays": analysis["overlays"],
                "observations": analysis["observations"],
            }
            for index, analysis in enumerate(analyses)
        ],
        "rubric_ranking": rank_rubric_candidates(rubrics),
        "criterion_difference_heatmap": criterion_difference_heatmap(rubrics),
        "performance_prediction": ranking_prediction(prediction_features),
        "evidence": analyses[0]["evidence"],
    }
