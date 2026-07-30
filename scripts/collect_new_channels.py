"""Pull upload history for screened channels and append them to the pool.

Runbook step 3 of docs/next-collection-run.md. Unlike ``deepen_channels.py``,
which rewrites the corpus for the channels already in it, this appends: the 84
existing channels stay untouched so the old and new populations can be compared
directly. That comparison is the reason the run exists.

    uv run python scripts/collect_new_channels.py --budget 2500

Reads artifacts/data/candidate_channels.json, writes the two pool files after
taking a timestamped backup of each. Costs ~5 quota units per channel: the
50-upload sample from the screen is reused rather than re-fetched.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from thumbnail_signal.collect.statistics import fetch_statistics, get_api_key
from thumbnail_signal.collect.uploads import fetch_upload_ids

CANDIDATES_PATH = "artifacts/data/candidate_channels.json"
VIDEOS_PATH = "artifacts/data/enriched_videos.json"
CHANNELS_PATH = "artifacts/data/enriched_channels.json"
MAX_PER_CHANNEL = 150

# Pool fields only; the screen's bookkeeping does not belong in the corpus.
CHANNEL_FIELDS = ("channel_id", "title", "uploads_playlist", "subscriber_count", "video_count")


def _backup(path: str, stamp: str) -> None:
    target = f"{path}.{stamp}.bak"
    shutil.copy2(path, target)
    print(f"  backed up {os.path.basename(path)} -> {os.path.basename(target)}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--budget", type=int, default=2500, help="quota unit cap")
    args = parser.parse_args()

    api_key = get_api_key()
    if not api_key:
        print("YOUTUBE_API_KEY not found")
        return 1

    with open(CANDIDATES_PATH) as handle:
        candidates = json.load(handle)
    if not candidates:
        print(f"{CANDIDATES_PATH} is empty — run discover_channels.py first")
        return 1

    with open(VIDEOS_PATH) as handle:
        videos: List[Dict[str, Any]] = json.load(handle)
    with open(CHANNELS_PATH) as handle:
        channels: List[Dict[str, Any]] = json.load(handle)

    known_channels = {c["channel_id"] for c in channels}
    known_videos = {v["video_id"] for v in videos}
    print(
        f"Pool before: {len(videos)} videos across {len(known_channels)} channels\n"
        f"Candidates to add: {len(candidates)}\n"
    )

    spent = 0
    new_videos: List[Dict[str, Any]] = []
    new_channels: List[Dict[str, Any]] = []

    for i, candidate in enumerate(candidates, 1):
        if spent + 5 > args.budget:
            print("  budget cap reached, stopping collection")
            break

        channel_id = candidate["channel_id"]
        if channel_id in known_channels:
            continue

        category = candidate.get("category")
        # Stats already paid for during the audience screen.
        sampled = {v["video_id"]: v for v in candidate.get("sampled_videos", [])}

        upload_ids = fetch_upload_ids(
            candidate["uploads_playlist"], api_key, limit=MAX_PER_CHANNEL
        )
        spent += -(-len(upload_ids) // 50)

        missing = [vid for vid in upload_ids if vid not in sampled]
        resolved = dict(sampled)
        if missing:
            resolved.update(fetch_statistics(missing, api_key))
            spent += -(-len(missing) // 50)

        kept = 0
        for video_id in upload_ids:
            record = resolved.get(video_id)
            if not record or video_id in known_videos:
                continue
            record["category"] = category
            new_videos.append(record)
            known_videos.add(video_id)
            kept += 1

        new_channels.append({k: candidate.get(k) for k in CHANNEL_FIELDS})
        known_channels.add(channel_id)

        title = (candidate.get("title") or channel_id)[:34]
        print(
            f"  [{i:3}/{len(candidates)}] {title:34} {kept:4} videos  "
            f"(median {candidate['median_views_sampled']:>9,.0f}, {spent}u)"
        )

    if not new_videos:
        print("\nNothing new collected — pool unchanged.")
        return 1

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    print("\nWriting pool:")
    _backup(VIDEOS_PATH, stamp)
    _backup(CHANNELS_PATH, stamp)

    videos.extend(new_videos)
    videos.sort(key=lambda r: (r.get("channel_id") or "", r.get("published_at") or ""))
    channels.extend(new_channels)

    with open(VIDEOS_PATH, "w") as handle:
        json.dump(videos, handle, indent=2)
    with open(CHANNELS_PATH, "w") as handle:
        json.dump(channels, handle, indent=2)

    print(
        f"\nAdded {len(new_videos)} videos across {len(new_channels)} channels "
        f"(~{spent} quota units)\n"
        f"Pool after: {len(videos)} videos across {len(channels)} channels"
    )
    print("\nNext: uv run python scripts/download_thumbnails.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
