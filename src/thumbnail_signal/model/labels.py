"""Construct within-channel relative-performance labels.

Raw view count is not a usable target: it is dominated by channel size and by
how long a video has been live. A 2-day-old upload on a 50k channel and a
3-year-old upload on a 5M channel say nothing about thumbnail quality when
compared directly.

The target is instead *relative* performance: did this video out-draw the
other uploads on its own channel, after adjusting for age? That is the question
the product actually claims to answer, and it holds channel identity, audience
size, topic, and upload cadence fixed by construction.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List

import numpy as np

# A video needs time to accumulate views before its total means anything.
MIN_AGE_DAYS = 14.0
# Shorts are served through a different surface with different view dynamics,
# and their thumbnails are rarely what drives the click.
MIN_DURATION_SECONDS = 60
# Below this, an age regression and a median split inside the channel are both
# too noisy to be worth including.
MIN_VIDEOS_PER_CHANNEL = 8


def video_age_days(published_at: str, now: datetime | None = None) -> float:
    reference = now or datetime.now(timezone.utc)
    published = datetime.fromisoformat(published_at.replace("Z", "+00:00"))
    return (reference - published).total_seconds() / 86400.0


def select_eligible(
    videos: List[Dict[str, Any]], now: datetime | None = None
) -> List[Dict[str, Any]]:
    """Filter to videos that can carry a meaningful performance label."""
    eligible = []
    for video in videos:
        if video.get("view_count") is None or not video.get("published_at"):
            continue
        if (video.get("duration_seconds") or 0) <= MIN_DURATION_SECONDS:
            continue
        age = video_age_days(video["published_at"], now)
        if age < MIN_AGE_DAYS:
            continue
        record = dict(video)
        record["age_days"] = age
        eligible.append(record)
    return eligible


def assign_labels(
    videos: List[Dict[str, Any]], now: datetime | None = None
) -> List[Dict[str, Any]]:
    """Label each video 1/0 for out/under-performing its channel baseline.

    Within a channel, ``log1p(views)`` is regressed on ``log1p(age_days)`` and
    the residual becomes the age-adjusted performance score. Labels are a
    median split of those residuals, which balances the classes per channel and
    removes any channel-level intercept the model could otherwise exploit.
    """
    eligible = select_eligible(videos, now)

    by_channel: Dict[str, List[Dict[str, Any]]] = {}
    for video in eligible:
        by_channel.setdefault(video["channel_id"], []).append(video)

    labelled: List[Dict[str, Any]] = []
    for channel_id, channel_videos in by_channel.items():
        if len(channel_videos) < MIN_VIDEOS_PER_CHANNEL:
            continue

        log_views = np.log1p([v["view_count"] for v in channel_videos])
        log_age = np.log1p([v["age_days"] for v in channel_videos])

        # Fit only when age actually varies within the channel; a batch of
        # same-day uploads has nothing to regress against.
        if np.ptp(log_age) > 1e-6:
            slope, intercept = np.polyfit(log_age, log_views, 1)
            residuals = log_views - (slope * log_age + intercept)
        else:
            residuals = log_views - log_views.mean()

        median = float(np.median(residuals))
        for video, residual in zip(channel_videos, residuals):
            record = dict(video)
            record["performance_residual"] = float(residual)
            record["label"] = int(residual > median)
            labelled.append(record)

    return labelled


def summarize(labelled: List[Dict[str, Any]]) -> Dict[str, Any]:
    channels = {video["channel_id"] for video in labelled}
    positives = sum(video["label"] for video in labelled)
    return {
        "videos": len(labelled),
        "channels": len(channels),
        "positive_rate": round(positives / len(labelled), 4) if labelled else 0.0,
        "min_age_days": MIN_AGE_DAYS,
        "min_duration_seconds": MIN_DURATION_SECONDS,
        "min_videos_per_channel": MIN_VIDEOS_PER_CHANNEL,
    }
