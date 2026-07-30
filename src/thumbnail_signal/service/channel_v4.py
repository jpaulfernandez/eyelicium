"""Live v4 channel profile with causal-history outcomes and rubric context."""

from __future__ import annotations

import threading
import time
from typing import Any

import numpy as np

from thumbnail_signal.collect.statistics import fetch_statistics, get_api_key
from thumbnail_signal.collect.uploads import fetch_upload_ids
from thumbnail_signal.service import channel as v3_channel
from thumbnail_signal.v4.inference import (
    candidate_feature_values,
    candidate_prediction,
    prediction_capability,
)
from thumbnail_signal.v4.labels import (
    MIN_AGE_DAYS,
    MIN_HISTORY_UPLOADS,
    build_causal_targets,
    expected_baseline_views,
    select_long_form,
)
from thumbnail_signal.v4.release import unavailable_prediction
from thumbnail_signal.v4.rubric import RubricEngine, RubricMeasurement
from thumbnail_signal.v4.semantics import cosine_similarity

MAX_UPLOADS_SCANNED = 120
LATEST_UPLOADS_RETURNED = 40
CACHE_TTL_SECONDS = 900

_cache: dict[str, tuple[float, dict[str, Any]]] = {}
_cache_lock = threading.Lock()
_scan_locks: dict[str, threading.Lock] = {}


def _raw_percentile(value: float, reference: list[float]) -> float:
    values = np.asarray(reference, dtype=np.float64)
    left = np.searchsorted(np.sort(values), value, side="left")
    right = np.searchsorted(np.sort(values), value, side="right")
    return round(100.0 * float(left + right) / (2.0 * len(values)), 1)


def _rubric_references(
    measurements: list[RubricMeasurement],
) -> dict[str, list[float]]:
    references: dict[str, list[float]] = {}
    for measurement in measurements:
        for criterion in measurement.rubric["criteria"]:
            if criterion["score"] is not None:
                references.setdefault(criterion["key"], []).append(
                    float(criterion["score"])
                )
        if measurement.rubric["score"] is not None:
            references.setdefault("overall", []).append(
                float(measurement.rubric["score"])
            )
    return references


def _raw_references(
    measurements: list[RubricMeasurement],
) -> dict[str, list[float]]:
    references: dict[str, list[float]] = {}
    for measurement in measurements:
        for key, value in measurement.raw_values.items():
            if np.isfinite(value):
                references.setdefault(key, []).append(float(value))
    return references


def _channel_percentiles(
    values: dict[str, float], references: dict[str, list[float]]
) -> dict[str, float]:
    return {
        key: _raw_percentile(value, references[key])
        for key, value in values.items()
        if key in references and len(references[key]) >= 2
    }


def _future_prediction_context(
    videos: list[dict[str, Any]], niche: str
) -> dict[str, Any]:
    eligible = sorted(
        (
            video
            for video in videos
            if video.get("grade_status") == "eligible"
            and video.get("view_count") is not None
            and video.get("age_days") is not None
        ),
        key=lambda video: (
            str(video.get("published_at") or ""),
            str(video.get("video_id") or ""),
        ),
    )
    context: dict[str, Any] = {
        "prediction_horizon_days": MIN_AGE_DAYS,
        "age_days": MIN_AGE_DAYS,
        "prior_uploads": len(eligible),
        "niche": niche,
    }
    if len(eligible) >= MIN_HISTORY_UPLOADS:
        context["expected_baseline_views"] = expected_baseline_views(
            eligible, MIN_AGE_DAYS
        )
    return context


def _prior_performance_values(
    history_ids: list[str],
    target_by_id: dict[str, dict[str, Any]],
) -> list[float]:
    return [
        float(target_by_id[video_id]["target_y"])
        for video_id in history_ids
        if video_id in target_by_id
        and target_by_id[video_id].get("target_y") is not None
    ][-20:]


def _raw_history_references(
    history_ids: list[str],
    measurement_by_id: dict[str, RubricMeasurement],
) -> dict[str, list[float]]:
    measurements = [
        measurement_by_id[video_id]
        for video_id in history_ids[-20:]
        if video_id in measurement_by_id
    ]
    return _raw_references(measurements)


def _profile_cache_key(identifier: str) -> str:
    normalized = identifier.strip().lower()
    if normalized.startswith("uc") and len(normalized) == 24:
        return normalized
    return normalized if normalized.startswith("@") else f"@{normalized}"


def _cached_profile(cache_key: str) -> dict[str, Any] | None:
    with _cache_lock:
        entry = _cache.get(cache_key)
        if entry and time.time() - entry[0] < CACHE_TTL_SECONDS:
            return entry[1]
    return None


def _scan_lock(cache_key: str) -> threading.Lock:
    with _cache_lock:
        return _scan_locks.setdefault(cache_key, threading.Lock())


def analyse_channel_v4(
    identifier: str,
    *,
    force_refresh: bool = False,
    rubric_engine: RubricEngine | None = None,
) -> dict[str, Any]:
    """Return one cached profile build for concurrent aliases of a channel."""
    cache_key = _profile_cache_key(identifier)
    if not force_refresh:
        cached = _cached_profile(cache_key)
        if cached is not None:
            return cached

    # React Strict Mode and concurrent callers can issue the same cold request
    # more than once. Only one thread performs the network/model work; waiters
    # re-check the cache after the leader completes.
    with _scan_lock(cache_key):
        if not force_refresh:
            cached = _cached_profile(cache_key)
            if cached is not None:
                return cached
        result = _build_channel_profile(identifier, rubric_engine=rubric_engine)
        with _cache_lock:
            _cache[cache_key] = (time.time(), result)
        return result


def _build_channel_profile(
    identifier: str,
    *,
    rubric_engine: RubricEngine | None = None,
) -> dict[str, Any]:
    api_key = get_api_key()
    if not api_key:
        raise v3_channel.ChannelUnavailable(
            "YOUTUBE_API_KEY is not configured on the server"
        )
    channel = v3_channel.resolve_channel_id(identifier, api_key)
    if not channel.get("uploads_playlist"):
        raise v3_channel.ChannelUnavailable("Channel has no public uploads playlist")

    ids = fetch_upload_ids(
        channel["uploads_playlist"], api_key, limit=MAX_UPLOADS_SCANNED
    )
    if not ids:
        raise v3_channel.ChannelUnavailable("Channel has no public uploads")
    resolved = list(fetch_statistics(ids, api_key).values())
    long_form = select_long_form(resolved)
    targets = build_causal_targets(resolved)
    target_by_id = {
        str(video.get("video_id")): video for video in targets if video.get("video_id")
    }
    recent = sorted(
        long_form,
        key=lambda video: str(video.get("published_at") or ""),
        reverse=True,
    )[:LATEST_UPLOADS_RETURNED]
    if not recent:
        raise v3_channel.ChannelUnavailable(
            "Channel has no public long-form uploads over 180 seconds"
        )

    engine = rubric_engine or RubricEngine()
    niche = next(
        (
            str(video.get("category"))
            for video in recent
            if video.get("category") in engine.semantic_measurer.prompts["niches"]
        ),
        "general",
    )
    future_prediction_context = _future_prediction_context(long_form, niche)
    future_prior_performance = [
        float(video["target_y"])
        for video in targets
        if video.get("target_y") is not None
    ][-20:]

    measurements: list[RubricMeasurement] = []
    measured_ids: list[str] = []
    for video in recent:
        video_id = str(video.get("video_id") or "")
        image = v3_channel._fetch_thumbnail(video_id)
        if image is None:
            continue
        measurement = engine.measure(
            image,
            str(video.get("title") or ""),
            niche=niche,
        )
        measurements.append(measurement)
        measured_ids.append(video_id)

    embeddings = [
        measurement.semantic.image_embedding
        for measurement in measurements
        if measurement.semantic.image_embedding is not None
    ]
    if len(embeddings) >= 2:
        for measurement in measurements:
            embedding = measurement.semantic.image_embedding
            if embedding is None:
                continue
            other_embeddings = [other for other in embeddings if other is not embedding]
            if other_embeddings:
                measurement.raw_values["clip_recent_channel_similarity"] = float(
                    np.mean(
                        [
                            cosine_similarity(embedding, other)
                            for other in other_embeddings
                        ]
                    )
                )

    # Re-score after recent-channel similarity exists, then build the channel
    # quartiles from those complete criterion values. A second pass attaches
    # bands without letting any video's performance label influence the rubric.
    for measurement in measurements:
        text_present = measurement.raw_values.get("textd_box_count", 0.0) > 0
        rescored = engine.score(
            measurement.raw_values,
            text_present=text_present,
            semantic_reason=measurement.semantic.reason,
            ocr_reason=measurement.ocr.reason,
        )
        rescored["recognition"] = measurement.rubric["recognition"]
        rescored["semantic_model"] = measurement.rubric["semantic_model"]
        measurement.rubric = rescored

    initial_references = _rubric_references(measurements)
    raw_references = _raw_references(measurements)
    measurement_by_id: dict[str, RubricMeasurement] = {}
    for video_id, measurement in zip(measured_ids, measurements):
        text_present = measurement.raw_values.get("textd_box_count", 0.0) > 0
        rescored = engine.score(
            measurement.raw_values,
            text_present=text_present,
            context_scores=initial_references,
            band_reference="channel_quartiles",
            semantic_reason=measurement.semantic.reason,
            ocr_reason=measurement.ocr.reason,
        )
        rescored["recognition"] = measurement.rubric["recognition"]
        rescored["semantic_model"] = measurement.rubric["semantic_model"]
        measurement.rubric = rescored
        measurement_by_id[video_id] = measurement

    uploads = []
    for video in recent:
        video_id = str(video.get("video_id") or "")
        outcome = target_by_id.get(video_id, video)
        video_measurement = measurement_by_id.get(video_id)
        if video_measurement:
            prediction_features = candidate_feature_values(
                raw_values=video_measurement.raw_values,
                rubric=video_measurement.rubric,
                image_embedding=video_measurement.semantic.image_embedding,
                title_embedding=video_measurement.semantic.title_embedding,
                context={
                    "age_days": outcome.get("age_days"),
                    "expected_baseline_views": outcome.get("expected_baseline_views"),
                    "prior_uploads": len(outcome.get("baseline_history_ids", [])),
                    "duration_seconds": video.get("duration_seconds"),
                    "category": video.get("category"),
                    "niche": niche,
                },
                prior_performance_values=_prior_performance_values(
                    [
                        str(history_id)
                        for history_id in outcome.get("baseline_history_ids", [])
                    ],
                    target_by_id,
                ),
                raw_reference_values=_raw_history_references(
                    [
                        str(history_id)
                        for history_id in outcome.get("baseline_history_ids", [])
                    ],
                    measurement_by_id,
                ),
            )
            performance_prediction = candidate_prediction(
                prediction_features,
                prediction_horizon_days=outcome.get("age_days"),
            )
        else:
            performance_prediction = unavailable_prediction("relative_lift")
        uploads.append(
            {
                "video_id": video_id,
                "title": video.get("title") or "",
                "published_at": video.get("published_at"),
                "duration_seconds": video.get("duration_seconds"),
                "views": video.get("view_count"),
                "thumbnail_url": video.get("thumbnail_url")
                or f"https://i.ytimg.com/vi/{video_id}/mqdefault.jpg",
                "youtube_url": f"https://www.youtube.com/watch?v={video_id}",
                "grade_status": outcome.get("grade_status"),
                "observed_relative_performance": (
                    {
                        "expected_baseline_views": outcome.get(
                            "expected_baseline_views"
                        ),
                        "ratio": (
                            round(float(np.exp(outcome["target_y"])), 4)
                            if outcome.get("target_y") is not None
                            else None
                        ),
                        "relative_lift": outcome.get("relative_lift"),
                        "class": outcome.get("performance_class"),
                        "target_y": outcome.get("target_y"),
                    }
                    if outcome.get("target_y") is not None
                    else None
                ),
                "rubric": video_measurement.rubric if video_measurement else None,
                "channel_percentiles": (
                    _channel_percentiles(video_measurement.raw_values, raw_references)
                    if video_measurement
                    else {}
                ),
                "performance_prediction": performance_prediction,
            }
        )

    public_result = {
        "version": "4.1.0",
        "channel": channel,
        "niche": niche,
        "uploads": uploads,
        "counts": {
            "scanned": len(resolved),
            "long_form": len(long_form),
            "returned": len(uploads),
            "rubric_measured": len(measurements),
        },
        "rubric": {
            "label": engine.config["label"],
            "criterion_score_references": initial_references,
        },
        "channel_context": {
            "available": bool(measurements),
            "reference_uploads": len(measurements),
            "percentile_basis": "latest measured long-form uploads",
        },
        "performance_prediction": prediction_capability("relative_lift"),
        # Internal context is cached for POST /v2/analyses and removed by the
        # public endpoint. It contains measurements, never uploaded user images.
        "_raw_feature_references": raw_references,
        "_prediction_raw_references": _raw_references(measurements[:20]),
        "_criterion_score_references": initial_references,
        "_recent_channel_embeddings": embeddings,
        "_prediction_context": future_prediction_context,
        "_prior_performance_values": future_prior_performance,
    }
    return public_result
