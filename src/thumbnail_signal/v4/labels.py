"""Causal-history relative-performance target for the v4 experiment."""

from __future__ import annotations

import math
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any

import numpy as np

MIN_AGE_DAYS = 14.0
MIN_DURATION_SECONDS = 180
MIN_HISTORY_UPLOADS = 20
MAX_HISTORY_UPLOADS = 50

UNDERPERFORM_RATIO = 0.75
OUTPERFORM_RATIO = 1.25


def video_age_days(published_at: str, now: datetime | None = None) -> float:
    reference = now or datetime.now(UTC)
    published = datetime.fromisoformat(published_at)
    return (reference - published).total_seconds() / 86400.0


def grade_status(video: dict[str, Any], now: datetime | None = None) -> str:
    if not video.get("published_at") or video.get("view_count") is None:
        return "missing_public_data"
    if (video.get("duration_seconds") or 0) <= MIN_DURATION_SECONDS:
        return "not_long_form"
    if video_age_days(str(video["published_at"]), now) < MIN_AGE_DAYS:
        return "too_early_to_grade"
    return "eligible"


def select_long_form(
    videos: Iterable[dict[str, Any]], now: datetime | None = None
) -> list[dict[str, Any]]:
    selected = []
    for video in videos:
        status = grade_status(video, now)
        if status == "not_long_form" or status == "missing_public_data":
            continue
        record = dict(video)
        record["grade_status"] = status
        if video.get("published_at"):
            record["age_days"] = video_age_days(str(video["published_at"]), now)
        selected.append(record)
    return selected


def expected_baseline_views(history: list[dict[str, Any]], age_days: float) -> float:
    """Estimate expected public views using only earlier channel uploads.

    The small history window supports a deliberately low-capacity log-age
    regression. Predictions are clipped to the historical 5th and 95th
    percentiles so a nearly flat age range cannot create an extreme baseline.
    """
    if len(history) < MIN_HISTORY_UPLOADS:
        raise ValueError(
            f"At least {MIN_HISTORY_UPLOADS} prior eligible uploads are required."
        )
    recent = history[-MAX_HISTORY_UPLOADS:]
    log_views = np.log1p([float(video["view_count"]) for video in recent])
    log_age = np.log1p([max(float(video["age_days"]), 0.0) for video in recent])
    target_age = math.log1p(max(float(age_days), 0.0))

    if float(np.ptp(log_age)) > 1e-8:
        slope, intercept = np.polyfit(log_age, log_views, 1)
        predicted_log = float(slope * target_age + intercept)
    else:
        predicted_log = float(np.median(log_views))

    low, high = np.percentile(log_views, [5, 95])
    predicted_log = float(np.clip(predicted_log, low, high))
    return float(max(0.0, np.expm1(predicted_log)))


def performance_class_from_ratio(ratio: float) -> str:
    if ratio < UNDERPERFORM_RATIO:
        return "underperform"
    if ratio > OUTPERFORM_RATIO:
        return "outperform"
    return "neutral"


def performance_class(target_y: float) -> str:
    return performance_class_from_ratio(math.exp(float(target_y)))


def relative_lift(target_y: float) -> float:
    return math.exp(float(target_y)) - 1.0


def build_causal_targets(
    videos: Iterable[dict[str, Any]], now: datetime | None = None
) -> list[dict[str, Any]]:
    """Build targets without using future uploads in any video's baseline."""
    long_form = select_long_form(videos, now)
    by_channel: dict[str, list[dict[str, Any]]] = {}
    for video in long_form:
        channel_id = video.get("channel_id")
        if not channel_id:
            continue
        by_channel.setdefault(str(channel_id), []).append(video)

    output: list[dict[str, Any]] = []
    for channel_id in sorted(by_channel):
        ordered = sorted(
            by_channel[channel_id],
            key=lambda video: (
                str(video.get("published_at") or ""),
                str(video.get("video_id") or ""),
            ),
        )
        eligible_history: list[dict[str, Any]] = []
        for video in ordered:
            record = dict(video)
            if record["grade_status"] != "eligible":
                record.update(
                    {
                        "expected_baseline_views": None,
                        "target_y": None,
                        "relative_lift": None,
                        "performance_class": None,
                        "baseline_history_ids": [],
                    }
                )
                output.append(record)
                continue

            # Simultaneous uploads (catalog batches share a publish second) are
            # ordered by video_id, but a tied sibling does not predate this
            # upload and must not enter its baseline.
            published_at = str(record.get("published_at") or "")
            history = [
                item
                for item in eligible_history
                if str(item.get("published_at") or "") < published_at
            ][-MAX_HISTORY_UPLOADS:]
            record["baseline_history_ids"] = [
                str(item.get("video_id") or "") for item in history
            ]
            if len(history) < MIN_HISTORY_UPLOADS:
                record.update(
                    {
                        "grade_status": "insufficient_prior_history",
                        "expected_baseline_views": None,
                        "target_y": None,
                        "relative_lift": None,
                        "performance_class": None,
                    }
                )
            else:
                expected = expected_baseline_views(history, float(record["age_days"]))
                target = math.log(
                    (float(record["view_count"]) + 1.0) / (expected + 1.0)
                )
                record.update(
                    {
                        "expected_baseline_views": round(expected, 4),
                        "target_y": float(target),
                        "relative_lift": float(relative_lift(target)),
                        "performance_class": performance_class(target),
                    }
                )
            output.append(record)
            # The current video's label never informs its own expected baseline,
            # but it becomes valid context for later uploads.
            eligible_history.append(record)

    return output
