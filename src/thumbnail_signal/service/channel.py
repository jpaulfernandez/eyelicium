"""Live channel analysis: the diagnostic product branch.

Builds a channel's observed performance lineup from the YouTube Data API —
uploads playlist, view statistics, age-adjusted residuals — and measures the
thumbnails at the top and bottom of that lineup.

Everything here is *observed*, not predicted. The lineup ranks videos by how
they actually performed against their own channel baseline, so it stays valid
and useful whether or not the predictive release gate passed. That is what
spec §1.2 requires the diagnostic branch to provide.

Resolution and metadata go through the official API rather than yt-dlp: spec
§30 prohibits DOM scraping YouTube pages when the API provides the data.
"""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional

import httpx
import numpy as np

from thumbnail_signal.collect.statistics import fetch_statistics, get_api_key
from thumbnail_signal.collect.uploads import fetch_upload_ids
from thumbnail_signal.features import decode_image, extract_features
from thumbnail_signal.model import labels as labelling

YOUTUBE_API_BASE = "https://www.googleapis.com/youtube/v3"

# How much history to scan. Enough for a stable age regression and tercile
# split without making the request take minutes.
MAX_UPLOADS_SCANNED = 120
# How many thumbnails to actually download and measure per request.
MAX_THUMBNAILS_ANALYSED = 48
# §17.5: diagnostic results require at least this many eligible videos.
MIN_ELIGIBLE_FOR_DIAGNOSTIC = 25

CACHE_TTL_SECONDS = 900

# Features surfaced in the lift table and in candidate observations. Restricted
# to ones that can be described to a creator in plain language.
EXPLANATION_FEATURES = [
    "brightness_mean",
    "contrast_rms",
    "saturation_mean",
    "colorfulness",
    "edge_density",
    "text_area_frac",
    "largest_skin_blob_frac",
    "dominant_color_frac",
    "warm_hue_frac",
    "title_length",
    "title_caps_ratio",
    "title_digit_count",
]

_cache: Dict[str, tuple[float, Dict[str, Any]]] = {}
_cache_lock = threading.Lock()


class ChannelNotFound(Exception):
    """The identifier did not resolve to a public channel."""


class ChannelUnavailable(Exception):
    """The channel resolved but cannot support a diagnostic scan."""


# --------------------------------------------------------------------------
# Resolution
# --------------------------------------------------------------------------


def resolve_channel_id(identifier: str, api_key: str) -> Dict[str, Any]:
    """Resolve a channel id, @handle, or legacy username to channel metadata.

    ``channels.list`` costs 1 quota unit and supports all three lookup forms,
    so no ``search.list`` call (100 units, and the first quota to run out) is
    ever needed here.
    """
    identifier = (identifier or "").strip()
    if not identifier:
        raise ChannelNotFound("Empty channel identifier")

    if identifier.startswith("UC") and len(identifier) == 24:
        params = {"id": identifier}
    elif identifier.startswith("@"):
        params = {"forHandle": identifier}
    else:
        params = {"forHandle": f"@{identifier}"}

    with httpx.Client(timeout=20.0) as client:
        response = client.get(
            f"{YOUTUBE_API_BASE}/channels",
            params={"part": "snippet,contentDetails,statistics", "key": api_key, **params},
        )
        if response.status_code != 200:
            raise ChannelNotFound(f"Channel lookup failed ({response.status_code})")
        items = response.json().get("items", [])

        # Legacy usernames predate handles and need a different parameter.
        if not items and not identifier.startswith("UC"):
            retry = client.get(
                f"{YOUTUBE_API_BASE}/channels",
                params={
                    "part": "snippet,contentDetails,statistics",
                    "forUsername": identifier.lstrip("@"),
                    "key": api_key,
                },
            )
            items = retry.json().get("items", []) if retry.status_code == 200 else []

    if not items:
        raise ChannelNotFound(f"No channel found for '{identifier}'")

    item = items[0]
    snippet = item.get("snippet", {})
    statistics = item.get("statistics", {})
    return {
        "channel_id": item["id"],
        "title": snippet.get("title"),
        "handle": snippet.get("customUrl"),
        "thumbnail": snippet.get("thumbnails", {}).get("default", {}).get("url"),
        "subscriber_count": _int_or_none(statistics.get("subscriberCount")),
        "video_count": _int_or_none(statistics.get("videoCount")),
        "uploads_playlist": item.get("contentDetails", {})
        .get("relatedPlaylists", {})
        .get("uploads"),
    }


# --------------------------------------------------------------------------
# Analysis
# --------------------------------------------------------------------------


def analyse_channel(identifier: str, *, force_refresh: bool = False) -> Dict[str, Any]:
    """Scan a channel and return its observed performance lineup + lift table."""
    cache_key = identifier.strip().lower()
    if not force_refresh:
        with _cache_lock:
            entry = _cache.get(cache_key)
            if entry and time.time() - entry[0] < CACHE_TTL_SECONDS:
                return entry[1]

    api_key = get_api_key()
    if not api_key:
        raise ChannelUnavailable("YOUTUBE_API_KEY is not configured on the server")

    channel = resolve_channel_id(identifier, api_key)
    if not channel.get("uploads_playlist"):
        raise ChannelUnavailable("Channel has no public uploads playlist")

    video_ids = fetch_upload_ids(
        channel["uploads_playlist"], api_key, limit=MAX_UPLOADS_SCANNED
    )
    if not video_ids:
        raise ChannelUnavailable("Channel has no public uploads")

    resolved = fetch_statistics(video_ids, api_key)
    videos = list(resolved.values())

    # Reuse the exact eligibility rules and age adjustment used in training, so
    # the lineup a creator sees is built the same way the model's labels were.
    eligible = labelling.select_eligible(videos)
    scanned_window = _window(videos)

    if len(eligible) < MIN_ELIGIBLE_FOR_DIAGNOSTIC:
        raise ChannelUnavailable(
            f"Only {len(eligible)} eligible long-form uploads at least "
            f"{int(labelling.MIN_AGE_DAYS)} days old; {MIN_ELIGIBLE_FOR_DIAGNOSTIC} are needed"
        )

    ranked = _rank_by_age_adjusted_performance(eligible)
    analysed = _measure_thumbnails(ranked[:MAX_THUMBNAILS_ANALYSED])
    lift = _lift_table(analysed)

    result = {
        "channel": channel,
        "profile_version": f"v2-observed-{len(ranked)}",
        "eligible_videos": len(ranked),
        "scanned_videos": len(videos),
        "thumbnails_measured": len(analysed),
        "window": scanned_window,
        "lineup": ranked,
        "measured": analysed,
        "lift_table": lift,
        "dispersion": _dispersion(ranked),
    }

    with _cache_lock:
        _cache[cache_key] = (time.time(), result)
    return result


def _rank_by_age_adjusted_performance(eligible: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Order videos worst-to-best on views residualised against age."""
    log_views = np.log1p([v["view_count"] for v in eligible])
    log_age = np.log1p([v["age_days"] for v in eligible])

    if np.ptp(log_age) > 1e-6:
        slope, intercept = np.polyfit(log_age, log_views, 1)
        residuals = log_views - (slope * log_age + intercept)
    else:
        residuals = log_views - log_views.mean()

    order = np.argsort(residuals)
    ranked = []
    for rank, idx in enumerate(order):
        video = dict(eligible[idx])
        video["performance_residual"] = float(residuals[idx])
        # Percentile within this channel's own history, not a global claim.
        video["observed_percentile"] = round(100.0 * rank / max(len(order) - 1, 1), 1)
        ranked.append(video)
    return ranked


def _measure_thumbnails(videos: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Download and measure each thumbnail, dropping any that fail to fetch."""

    def measure(video: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        image = _fetch_thumbnail(video["video_id"])
        if image is None:
            return None
        record = dict(video)
        record["features"] = extract_features(image, video.get("title") or "")
        return record

    with ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(measure, videos))
    return [r for r in results if r is not None]


def _fetch_thumbnail(video_id: str):
    """hqdefault is letterboxed to 4:3; only true 16:9 variants are used."""
    for variant in ("maxresdefault", "mqdefault"):
        try:
            response = httpx.get(
                f"https://i.ytimg.com/vi/{video_id}/{variant}.jpg", timeout=15.0
            )
        except httpx.HTTPError:
            continue
        if response.status_code == 200 and response.content:
            try:
                return decode_image(response.content)
            except Exception:
                continue
    return None


def _lift_table(analysed: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Top-tercile vs bottom-tercile medians for each explanation feature (§17.6).

    Reported as observed medians with a bootstrap interval on the difference.
    This is descriptive: it says what the channel's stronger thumbnails have
    looked like, not what would happen if a thumbnail were changed.
    """
    if len(analysed) < 9:
        return []

    tercile = max(3, len(analysed) // 3)
    bottom = analysed[:tercile]
    top = analysed[-tercile:]
    rng = np.random.default_rng(20260726)

    table = []
    for name in EXPLANATION_FEATURES:
        top_values = np.array([v["features"][name] for v in top])
        bottom_values = np.array([v["features"][name] for v in bottom])
        difference = float(np.median(top_values) - np.median(bottom_values))

        boot = [
            np.median(rng.choice(top_values, len(top_values)))
            - np.median(rng.choice(bottom_values, len(bottom_values)))
            for _ in range(400)
        ]
        low, high = np.percentile(boot, [2.5, 97.5])

        # An interval spanning zero means the channel's stronger and weaker
        # thumbnails are not distinguishable on this measurement.
        table.append(
            {
                "feature": name,
                "top_median": round(float(np.median(top_values)), 4),
                "bottom_median": round(float(np.median(bottom_values)), 4),
                "difference": round(difference, 4),
                "ci95": [round(float(low), 4), round(float(high), 4)],
                "separates": bool(low > 0 or high < 0),
                "n_top": len(top),
                "n_bottom": len(bottom),
            }
        )

    table.sort(key=lambda row: (not row["separates"], -abs(row["difference"])))
    return table


def _dispersion(ranked: List[Dict[str, Any]]) -> float:
    """Spread of age-adjusted performance; a flat channel is hard to rank."""
    residuals = np.array([v["performance_residual"] for v in ranked])
    return round(float(np.std(residuals)), 4)


def _window(videos: List[Dict[str, Any]]) -> Dict[str, Any]:
    dates = sorted(v["published_at"] for v in videos if v.get("published_at"))
    return {
        "from": dates[0][:10] if dates else "",
        "to": dates[-1][:10] if dates else "",
        "eligible_videos": len(videos),
    }


def _int_or_none(value: Any) -> Optional[int]:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
