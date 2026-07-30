"""Discover and screen new channels that have a real audience.

Runbook steps 1 and 2 of docs/next-collection-run.md. Discovery is the only
thing ``search.list`` is used for; every screening call after that runs on the
cheap bucket so an exhausted Search Queries budget does not strand the run.

    uv run python scripts/discover_channels.py --budget 6000

Writes artifacts/data/candidate_channels.json — the accepted channels plus the
sampled videos already fetched for them, so the collection pass does not pay
for the same 50 uploads twice. Reads nothing from artifacts/models/.

The screen is the point of the run: a channel is only kept if the median view
count of its recent long-form uploads clears MIN_MEDIAN_VIEWS. Growing the
dataset with micro-channels is the specific failure this run exists to avoid.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics as stats_mod
import sys
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

import httpx

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from thumbnail_signal.collect.statistics import fetch_statistics, get_api_key
from thumbnail_signal.collect.uploads import fetch_channel_details, fetch_upload_ids

YOUTUBE_API_BASE = "https://www.googleapis.com/youtube/v3"
CHANNELS_PATH = "artifacts/data/enriched_channels.json"
CANDIDATES_PATH = "artifacts/data/candidate_channels.json"

# The threshold the whole run is about. Channels below it are what currently
# carry the published macro AUC.
MIN_MEDIAN_VIEWS = 10_000
# MIN_VIDEOS_PER_CHANNEL is 8 after the >60s and >=14d filters, so a channel
# needs a real back catalogue to survive labelling.
MIN_UPLOAD_COUNT = 25
# Cheap prefilter before spending 2 units per channel on a view-median sample.
MIN_SUBSCRIBERS = 20_000
SAMPLE_SIZE = 50

MIN_DURATION_SECONDS = 60
MIN_AGE_DAYS = 14.0

SEARCH_COST = 100

# Biased away from the SEO-farm tech content that dominates the current 67
# trained channels. type=video ranks on real viewership, so it surfaces
# channels with an audience at a much higher accept rate than type=channel.
#
# The category tag is the existing pool's own taxonomy, not YouTube's
# categoryId. It is not a model feature — extract.py excludes video-level
# metadata on purpose — but write_dataset_shape.py charts it, so carrying it
# keeps the new channels from landing in an untagged bucket.
VIDEO_QUERIES = [
    ("documentary video essay", "entertainment"),
    ("home cooking recipe", "food_cooking"),
    ("live band performance", "music_podcasts"),
    ("science explained", "education"),
    ("history deep dive", "education"),
    ("stand up comedy set", "entertainment"),
    ("marathon training", "fitness_health"),
    ("solo travel vlog", "travel_lifestyle"),
    ("personal finance explained", "finance_business"),
    ("woodworking project build", "vlog"),
    ("car restoration", "vlog"),
    ("oil painting timelapse", "entertainment"),
    ("classical piano performance", "music_podcasts"),
    ("wildlife photography", "travel_lifestyle"),
    ("language learning lesson", "education"),
    ("architecture tour", "travel_lifestyle"),
    ("sourdough baking", "food_cooking"),
    ("film analysis breakdown", "entertainment"),
]

CHANNEL_QUERIES = [
    ("independent journalism", "news_politics"),
    ("educational animation", "education"),
    ("ceramics pottery studio", "vlog"),
    ("long form podcast", "music_podcasts"),
    ("sailing expedition", "travel_lifestyle"),
    ("urban planning", "news_politics"),
]


def _search(
    client: httpx.Client, api_key: str, query: str, kind: str
) -> List[str]:
    """Return channel ids from one search call, or [] if the bucket is spent."""
    params = {
        "part": "snippet",
        "q": query,
        "type": kind,
        "maxResults": 50,
        "key": api_key,
    }
    if kind == "video":
        # Long-form only; Shorts channels do not survive the >60s filter.
        params["videoDuration"] = "medium"
    response = client.get(f"{YOUTUBE_API_BASE}/search", params=params)
    if response.status_code in (403, 429):
        return []
    response.raise_for_status()

    ids = []
    for item in response.json().get("items", []):
        snippet = item.get("snippet", {})
        channel_id = snippet.get("channelId") or item.get("id", {}).get("channelId")
        if channel_id:
            ids.append(channel_id)
    return ids


def _screen_channel(
    detail: Dict[str, Any], api_key: str, now: datetime
) -> Dict[str, Any] | None:
    """Sample recent uploads and return the channel if its audience is real.

    Costs 2 quota units: one playlist page, one statistics batch.
    """
    playlist = detail.get("uploads_playlist")
    if not playlist:
        return None

    video_ids = fetch_upload_ids(playlist, api_key, limit=SAMPLE_SIZE)
    if not video_ids:
        return None

    resolved = fetch_statistics(video_ids, api_key)

    eligible = []
    for record in resolved.values():
        if (record.get("duration_seconds") or 0) <= MIN_DURATION_SECONDS:
            continue
        published = record.get("published_at")
        if not published:
            continue
        age = now - datetime.fromisoformat(published.replace("Z", "+00:00"))
        if age < timedelta(days=MIN_AGE_DAYS):
            continue
        if record.get("view_count") is None:
            continue
        eligible.append(record)

    if len(eligible) < 8:
        return None

    median_views = stats_mod.median(r["view_count"] for r in eligible)
    if median_views < MIN_MEDIAN_VIEWS:
        return None

    return {
        **detail,
        "median_views_sampled": median_views,
        "eligible_in_sample": len(eligible),
        "sampled_videos": list(resolved.values()),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--budget", type=int, default=6000, help="quota unit cap")
    parser.add_argument("--target", type=int, default=300, help="channels to accept")
    args = parser.parse_args()

    api_key = get_api_key()
    if not api_key:
        print("YOUTUBE_API_KEY not found")
        return 1

    with open(CHANNELS_PATH) as handle:
        known = {c["channel_id"] for c in json.load(handle)}
    print(f"{len(known)} channels already in the pool — these are skipped\n")

    spent = 0
    now = datetime.now(timezone.utc)
    candidate_ids: List[str] = []
    seen: set[str] = set(known)
    # First query to surface a channel wins its category tag.
    category_of: Dict[str, str] = {}

    print("=== Discovery (search.list, 100u per call) ===")
    plan = [("video", q, c) for q, c in VIDEO_QUERIES] + [
        ("channel", q, c) for q, c in CHANNEL_QUERIES
    ]
    with httpx.Client(timeout=30.0) as client:
        for kind, query, category in plan:
            if spent + SEARCH_COST > args.budget:
                print("  budget cap reached, stopping discovery")
                break
            found = _search(client, api_key, query, kind)
            spent += SEARCH_COST
            fresh = [cid for cid in found if cid not in seen]
            seen.update(fresh)
            candidate_ids.extend(fresh)
            for cid in fresh:
                category_of[cid] = category
            if not found:
                print(f"  [{kind:7}] {query[:34]:34} search bucket exhausted — stopping")
                break
            print(
                f"  [{kind:7}] {query[:34]:34} {len(found):3} hits, "
                f"{len(fresh):3} new  (spent {spent}u)"
            )

    print(f"\n{len(candidate_ids)} unique new candidate channels\n")
    if not candidate_ids:
        print("Nothing to screen.")
        return 1

    print("=== Cheap prefilter (channels.list, 1u per 50) ===")
    details = fetch_channel_details(candidate_ids, api_key)
    spent += -(-len(candidate_ids) // 50)

    prefiltered = [
        d
        for d in details.values()
        if (d.get("video_count") or 0) >= MIN_UPLOAD_COUNT
        and (d.get("subscriber_count") or 0) >= MIN_SUBSCRIBERS
        and d.get("uploads_playlist")
    ]
    prefiltered.sort(key=lambda d: -(d.get("subscriber_count") or 0))
    print(
        f"  resolved {len(details)}, {len(prefiltered)} pass "
        f"(>={MIN_UPLOAD_COUNT} uploads, >={MIN_SUBSCRIBERS:,} subs)  (spent {spent}u)\n"
    )

    print(f"=== Audience screen (2u each, median views >= {MIN_MEDIAN_VIEWS:,}) ===")
    accepted: List[Dict[str, Any]] = []
    for i, detail in enumerate(prefiltered, 1):
        if spent + 2 > args.budget or len(accepted) >= args.target:
            print("  stopping: budget or target reached")
            break
        result = _screen_channel(detail, api_key, now)
        spent += 2
        title = (detail.get("title") or detail["channel_id"])[:36]
        if result:
            result["category"] = category_of.get(detail["channel_id"])
            accepted.append(result)
            print(
                f"  [{i:3}/{len(prefiltered)}] {title:36} "
                f"median {result['median_views_sampled']:>10,.0f}  ACCEPT "
                f"({len(accepted)} kept, {spent}u)"
            )
        elif i % 10 == 0:
            print(f"  [{i:3}/{len(prefiltered)}] {title:36} ... {len(accepted)} kept, {spent}u")

    os.makedirs(os.path.dirname(CANDIDATES_PATH), exist_ok=True)
    with open(CANDIDATES_PATH, "w") as handle:
        json.dump(accepted, handle, indent=2)

    print(f"\nAccepted {len(accepted)} channels, ~{spent} quota units spent")
    print(f"Wrote {CANDIDATES_PATH}")
    if accepted:
        medians = sorted(c["median_views_sampled"] for c in accepted)
        print(
            f"Median-views distribution: min {medians[0]:,.0f}  "
            f"p50 {medians[len(medians) // 2]:,.0f}  max {medians[-1]:,.0f}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
