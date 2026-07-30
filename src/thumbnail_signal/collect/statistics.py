"""Fetch view statistics for collected videos.

The discovery passes in ``scripts/`` collect video *identity* (id, title,
thumbnail URL) via ``search.list`` but never fetch ``statistics``, so the
resulting datasets carry no target variable. ``videos.list`` costs 1 quota unit
per call regardless of how many ids are batched into it (max 50), which makes
back-filling the whole corpus cost ~26 units.
"""

from __future__ import annotations

import os
import re
from collections.abc import Iterable, Iterator
from typing import Any

import httpx

YOUTUBE_API_BASE = "https://www.googleapis.com/youtube/v3"
BATCH_SIZE = 50

_DURATION_RE = re.compile(
    r"^P(?:(?P<days>\d+)D)?T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+)S)?$"
)


def get_api_key() -> str:
    """Resolve the YouTube Data API key from the environment or dotenv files."""
    key = os.environ.get("YOUTUBE_API_KEY")
    if key:
        return key
    for path in (".env.local", ".env"):
        if not os.path.exists(path):
            continue
        with open(path) as handle:
            for line in handle:
                name, _, value = line.partition("=")
                if name.strip().upper() == "YOUTUBE_API_KEY":
                    return value.strip().strip("\"'")
    return ""


def parse_iso8601_duration(value: str | None) -> int | None:
    """Convert an ISO-8601 duration (``PT19M39S``) to whole seconds."""
    if not value:
        return None
    match = _DURATION_RE.match(value)
    if not match:
        return None
    parts = {unit: int(raw or 0) for unit, raw in match.groupdict().items()}
    return (
        parts["days"] * 86400
        + parts["hours"] * 3600
        + parts["minutes"] * 60
        + parts["seconds"]
    )


def _batched(items: list[str], size: int) -> Iterator[list[str]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


def fetch_statistics(
    video_ids: Iterable[str],
    api_key: str,
    *,
    timeout: float = 20.0,
) -> dict[str, dict[str, Any]]:
    """Return ``{video_id: record}`` for every id the API still resolves.

    Videos that were deleted or made private between discovery and now are
    simply absent from the response; callers should treat a missing key as
    "no longer eligible" rather than as an error.
    """
    ids = [vid for vid in dict.fromkeys(video_ids) if vid]
    resolved: dict[str, dict[str, Any]] = {}

    with httpx.Client(timeout=timeout) as client:
        for batch in _batched(ids, BATCH_SIZE):
            response = client.get(
                f"{YOUTUBE_API_BASE}/videos",
                params={
                    "part": "statistics,contentDetails,snippet",
                    "id": ",".join(batch),
                    "key": api_key,
                },
            )
            if response.status_code == 403:
                raise RuntimeError(
                    "YouTube API returned 403 (quota exhausted or key rejected): "
                    f"{response.text[:200]}"
                )
            response.raise_for_status()

            for item in response.json().get("items", []):
                stats = item.get("statistics", {})
                snippet = item.get("snippet", {})
                details = item.get("contentDetails", {})
                resolved[item["id"]] = {
                    "video_id": item["id"],
                    "channel_id": snippet.get("channelId"),
                    "channel_title": snippet.get("channelTitle"),
                    "title": snippet.get("title"),
                    "youtube_category_id": snippet.get("categoryId"),
                    "published_at": snippet.get("publishedAt"),
                    "duration_seconds": parse_iso8601_duration(details.get("duration")),
                    "view_count": _as_int(stats.get("viewCount")),
                    "like_count": _as_int(stats.get("likeCount")),
                    "comment_count": _as_int(stats.get("commentCount")),
                    "thumbnail_url": f"https://i.ytimg.com/vi/{item['id']}/hqdefault.jpg",
                }

    return resolved


def _as_int(value: Any) -> int | None:
    """Counts arrive as strings, and hidden like/comment counts are omitted."""
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
