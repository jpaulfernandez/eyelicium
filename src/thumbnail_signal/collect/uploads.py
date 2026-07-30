"""Pull a channel's upload history via its uploads playlist.

Discovery used ``search.list`` at 100 quota units per call to fetch 25 videos
per channel. Walking the channel's uploads playlist instead costs 1 unit per 50
videos — roughly 200x cheaper per video — and it draws on a separate quota
metric from Search Queries, so it keeps working after the daily search budget
is spent.

More videos per channel is what the labelling actually needs: the within-
channel age regression and median split are both unstable at the ~16 videos
per channel that search returned.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, Iterator, List

import httpx

YOUTUBE_API_BASE = "https://www.googleapis.com/youtube/v3"
PAGE_SIZE = 50


def _batched(items: List[str], size: int) -> Iterator[List[str]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


def fetch_channel_details(
    channel_ids: Iterable[str], api_key: str, *, timeout: float = 20.0
) -> Dict[str, Dict[str, Any]]:
    """Resolve each channel's uploads playlist id and public counts."""
    ids = [cid for cid in dict.fromkeys(channel_ids) if cid]
    details: Dict[str, Dict[str, Any]] = {}

    with httpx.Client(timeout=timeout) as client:
        for batch in _batched(ids, PAGE_SIZE):
            response = client.get(
                f"{YOUTUBE_API_BASE}/channels",
                params={
                    "part": "contentDetails,statistics,snippet",
                    "id": ",".join(batch),
                    "key": api_key,
                },
            )
            response.raise_for_status()
            for item in response.json().get("items", []):
                related = item.get("contentDetails", {}).get("relatedPlaylists", {})
                stats = item.get("statistics", {})
                details[item["id"]] = {
                    "channel_id": item["id"],
                    "title": item.get("snippet", {}).get("title"),
                    "uploads_playlist": related.get("uploads"),
                    "subscriber_count": _as_int(stats.get("subscriberCount")),
                    "video_count": _as_int(stats.get("videoCount")),
                }

    return details


def fetch_upload_ids(
    playlist_id: str,
    api_key: str,
    *,
    limit: int = 150,
    timeout: float = 20.0,
) -> List[str]:
    """Return up to ``limit`` video ids from a uploads playlist, newest first."""
    collected: List[str] = []
    page_token: str | None = None

    with httpx.Client(timeout=timeout) as client:
        while len(collected) < limit:
            params = {
                "part": "contentDetails",
                "playlistId": playlist_id,
                "maxResults": min(PAGE_SIZE, limit - len(collected)),
                "key": api_key,
            }
            if page_token:
                params["pageToken"] = page_token

            response = client.get(f"{YOUTUBE_API_BASE}/playlistItems", params=params)
            if response.status_code in (403, 404):
                # Private or terminated channels surface here; skip them.
                break
            response.raise_for_status()
            payload = response.json()

            for item in payload.get("items", []):
                video_id = item.get("contentDetails", {}).get("videoId")
                if video_id:
                    collected.append(video_id)

            page_token = payload.get("nextPageToken")
            if not page_token:
                break

    return collected


def _as_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
