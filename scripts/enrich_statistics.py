"""Back-fill view statistics onto every real video collected so far.

Discovery wrote identity-only records across three files; this unions them,
fetches the missing ``statistics``/``contentDetails``, and writes a single
labelled-ready dataset to ``artifacts/data/enriched_videos.json``.

    uv run python scripts/enrich_statistics.py
"""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from thumbnail_signal.collect.statistics import fetch_statistics, get_api_key

SOURCE_FILES = [
    "artifacts/data/max_videos.json",
    "artifacts/data/live_videos.json",
    "artifacts/data/real_videos.json",
]
OUTPUT_PATH = "artifacts/data/enriched_videos.json"


def load_discovered() -> dict:
    """Union the discovery passes, keeping the first record seen per video."""
    discovered: dict = {}
    for path in SOURCE_FILES:
        if not os.path.exists(path):
            print(f"  skip {path} (missing)")
            continue
        with open(path) as handle:
            records = json.load(handle)
        new = sum(1 for r in records if r["video_id"] not in discovered)
        for record in records:
            discovered.setdefault(record["video_id"], record)
        print(f"  {path}: {len(records)} records, {new} new")
    return discovered


def main() -> int:
    api_key = get_api_key()
    if not api_key:
        print("YOUTUBE_API_KEY not found in environment, .env.local, or .env")
        return 1

    print("Unioning discovery passes...")
    discovered = load_discovered()
    print(f"\n{len(discovered)} unique videos to enrich")

    calls = -(-len(discovered) // 50)
    print(f"videos.list batches: {calls} (~{calls} quota units)\n")

    resolved = fetch_statistics(discovered.keys(), api_key)
    print(f"Resolved {len(resolved)} / {len(discovered)} videos")
    print(f"  {len(discovered) - len(resolved)} unavailable (deleted or private)")

    enriched = []
    for video_id, record in resolved.items():
        # Discovery carries the search category, which the API does not return.
        record["category"] = discovered[video_id].get("category")
        enriched.append(record)

    enriched.sort(key=lambda r: (r["channel_id"] or "", r["published_at"] or ""))

    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    with open(OUTPUT_PATH, "w") as handle:
        json.dump(enriched, handle, indent=2)

    with_views = sum(1 for r in enriched if r["view_count"] is not None)
    channels = len({r["channel_id"] for r in enriched})
    print(f"\nWrote {OUTPUT_PATH}")
    print(f"  {len(enriched)} videos across {channels} channels")
    print(f"  {with_views} with a usable view count")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
