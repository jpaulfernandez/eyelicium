"""Expand every known channel from ~16 sampled videos to its recent upload history.

Uses the uploads playlist rather than search, so it costs ~1 quota unit per 50
videos and does not touch the Search Queries daily budget.

    uv run python scripts/deepen_channels.py

Overwrites artifacts/data/enriched_videos.json with the deeper corpus.
"""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from thumbnail_signal.collect.statistics import fetch_statistics, get_api_key
from thumbnail_signal.collect.uploads import fetch_channel_details, fetch_upload_ids

ENRICHED_PATH = "artifacts/data/enriched_videos.json"
CHANNELS_PATH = "artifacts/data/enriched_channels.json"
MAX_PER_CHANNEL = 150


def main() -> int:
    api_key = get_api_key()
    if not api_key:
        print("YOUTUBE_API_KEY not found")
        return 1

    with open(ENRICHED_PATH) as handle:
        existing = json.load(handle)

    # Categories come from the original search pass; the playlist API has none.
    categories = {}
    for video in existing:
        categories.setdefault(video["channel_id"], video.get("category"))

    channel_ids = sorted(categories)
    print(f"Deepening {len(channel_ids)} known channels (cap {MAX_PER_CHANNEL} uploads each)\n")

    details = fetch_channel_details(channel_ids, api_key)
    print(f"Resolved uploads playlist for {len(details)} / {len(channel_ids)} channels\n")

    all_video_ids: list[str] = []
    units = 1
    for i, channel_id in enumerate(channel_ids, 1):
        detail = details.get(channel_id)
        if not detail or not detail.get("uploads_playlist"):
            print(f"  [{i}/{len(channel_ids)}] {channel_id} — no uploads playlist, skipped")
            continue

        ids = fetch_upload_ids(
            detail["uploads_playlist"], api_key, limit=MAX_PER_CHANNEL
        )
        units += -(-len(ids) // 50)
        all_video_ids.extend(ids)
        print(
            f"  [{i}/{len(channel_ids)}] {(detail.get('title') or channel_id)[:38]:38} "
            f"{len(ids):4} uploads"
        )

    unique_ids = list(dict.fromkeys(all_video_ids))
    print(f"\n{len(unique_ids)} unique videos collected (~{units} playlist quota units)")

    stat_calls = -(-len(unique_ids) // 50)
    print(f"Fetching statistics in {stat_calls} batches (~{stat_calls} units)...")
    resolved = fetch_statistics(unique_ids, api_key)
    print(f"  resolved {len(resolved)} / {len(unique_ids)}")

    enriched = []
    for video_id, record in resolved.items():
        record["category"] = categories.get(record["channel_id"])
        enriched.append(record)
    enriched.sort(key=lambda r: (r["channel_id"] or "", r["published_at"] or ""))

    with open(ENRICHED_PATH, "w") as handle:
        json.dump(enriched, handle, indent=2)
    with open(CHANNELS_PATH, "w") as handle:
        json.dump(list(details.values()), handle, indent=2)

    channels = len({r["channel_id"] for r in enriched})
    print(f"\nWrote {ENRICHED_PATH}: {len(enriched)} videos across {channels} channels")
    print(f"Wrote {CHANNELS_PATH}: {len(details)} channels")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
