"""Seal the shape of the training data into an artifact the web app can read.

    uv run python scripts/write_dataset_shape.py

The methodology page shows what the model was fitted on. Rather than hand-write
those figures into the UI, they are counted here from the same files the training
run used and written to artifacts/reports/dataset-shape.json.

Every count is reproducible: the eligibility funnel is replayed against
``trained_at`` from the sealed metrics, not against the wall clock, so re-running
this script months later reproduces the run's own numbers instead of drifting as
videos age past the 14-day threshold.
"""

import json
import os
import sys
from collections import Counter
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from thumbnail_signal.model import labels as labelling

ENRICHED_PATH = "artifacts/data/enriched_videos.json"
TRAINING_SET_PATH = "artifacts/data/training_set.json"
METRICS_PATH = "artifacts/models/metrics.json"
THUMBNAIL_DIR = "artifacts/thumbnails"
OUTPUT_PATH = "artifacts/reports/dataset-shape.json"

# Buckets are labelled for a reader, not derived from the data, so they stay
# fixed across runs and two runs remain comparable.
AGE_BUCKETS = [
    (14, 30, "2–4 weeks"),
    (30, 90, "1–3 months"),
    (90, 180, "3–6 months"),
    (180, 365, "6–12 months"),
    (365, 730, "1–2 years"),
    (730, 1825, "2–5 years"),
    (1825, float("inf"), "5+ years"),
]

CHANNEL_DEPTH_BUCKETS = [
    (8, 25, "8–24"),
    (25, 50, "25–49"),
    (50, 75, "50–74"),
    (75, 100, "75–99"),
    (100, 125, "100–124"),
    (125, 151, "125–150"),
]

CATEGORY_LABELS = {
    "tech": "Tech",
    "gaming": "Gaming",
    "education": "Education",
    "food_cooking": "Food & cooking",
    "fitness_health": "Fitness & health",
    "vlog": "Vlog",
    "finance_business": "Finance & business",
    "music_podcasts": "Music & podcasts",
    "beauty_fashion": "Beauty & fashion",
    "travel_lifestyle": "Travel & lifestyle",
    "news_politics": "News & politics",
}


def percentile(sorted_values, fraction):
    """Nearest-rank percentile — no interpolation between real observations."""
    if not sorted_values:
        return 0
    index = min(len(sorted_values) - 1, int(round(fraction * (len(sorted_values) - 1))))
    return sorted_values[index]


def bucket_counts(values, buckets):
    counts = Counter()
    for value in values:
        for lower, upper, label in buckets:
            if lower <= value < upper:
                counts[label] += 1
                break
    return [
        {"label": label, "count": counts.get(label, 0)}
        for _, _, label in buckets
    ]


def stage(name, description, videos):
    return {
        "id": name,
        "description": description,
        "videos": len(videos),
        "channels": len({v["channel_id"] for v in videos}),
    }


def build_funnel(enriched, trained_at):
    """Replay the eligibility filters in the order train_model.py applies them."""
    stages = [stage("collected", "Collected from the public YouTube API", enriched)]

    with_stats = [
        v for v in enriched
        if v.get("view_count") is not None and v.get("published_at")
    ]
    stages.append(stage("with_stats", "Have view counts and a publish date", with_stats))

    long_form = [
        v for v in with_stats
        if (v.get("duration_seconds") or 0) > labelling.MIN_DURATION_SECONDS
    ]
    stages.append(
        stage(
            "long_form",
            f"Longer than {labelling.MIN_DURATION_SECONDS}s — Shorts excluded",
            long_form,
        )
    )

    aged = [
        v for v in long_form
        if labelling.video_age_days(v["published_at"], trained_at) >= labelling.MIN_AGE_DAYS
    ]
    stages.append(
        stage(
            "aged",
            f"At least {labelling.MIN_AGE_DAYS:.0f} days old",
            aged,
        )
    )

    by_channel = {}
    for video in aged:
        by_channel.setdefault(video["channel_id"], []).append(video)
    deep_enough = [
        v
        for videos in by_channel.values()
        if len(videos) >= labelling.MIN_VIDEOS_PER_CHANNEL
        for v in videos
    ]
    stages.append(
        stage(
            "channel_depth",
            f"On a channel with at least {labelling.MIN_VIDEOS_PER_CHANNEL} eligible uploads",
            deep_enough,
        )
    )

    cached = [
        v for v in deep_enough
        if os.path.exists(os.path.join(THUMBNAIL_DIR, f"{v['video_id']}.jpg"))
    ]
    stages.append(stage("thumbnail_cached", "Thumbnail downloaded and readable", cached))

    return stages


def main() -> int:
    with open(METRICS_PATH) as handle:
        metrics = json.load(handle)
    with open(ENRICHED_PATH) as handle:
        enriched = json.load(handle)
    with open(TRAINING_SET_PATH) as handle:
        training_set = json.load(handle)

    trained_at = datetime.fromisoformat(metrics["trained_at"])
    funnel = build_funnel(enriched, trained_at)

    final = funnel[-1]
    if final["videos"] != metrics["n_videos"] or final["channels"] != metrics["n_channels"]:
        print(
            f"Replayed funnel ends at {final['videos']} videos / {final['channels']} channels "
            f"but metrics.json records {metrics['n_videos']} / {metrics['n_channels']}. "
            "The data files have moved on from the sealed run; retrain before publishing.",
            file=sys.stderr,
        )
        return 1

    per_channel = sorted(Counter(v["channel_id"] for v in training_set).values())
    ages = sorted(v["age_days"] for v in training_set)
    views = sorted(v["view_count"] for v in training_set)

    categories = Counter(v.get("category") for v in training_set)
    category_rows = [
        {
            "key": key or "uncategorised",
            "label": CATEGORY_LABELS.get(key, "Uncategorised"),
            "videos": count,
        }
        for key, count in categories.most_common()
    ]

    shape = {
        "generated_at": datetime.now().astimezone().isoformat(),
        "anchored_to_trained_at": metrics["trained_at"],
        "model_version": metrics["model_version"],
        "thresholds": {
            "min_age_days": labelling.MIN_AGE_DAYS,
            "min_duration_seconds": labelling.MIN_DURATION_SECONDS,
            "min_videos_per_channel": labelling.MIN_VIDEOS_PER_CHANNEL,
        },
        "funnel": funnel,
        "totals": {
            "videos": len(training_set),
            "channels": len(per_channel),
            "features": metrics["n_features"],
            "folds": 5,
        },
        "label_balance": {
            "outperformed": sum(1 for v in training_set if v["label"] == 1),
            "underperformed": sum(1 for v in training_set if v["label"] == 0),
        },
        "videos_per_channel": {
            "min": per_channel[0],
            "p25": percentile(per_channel, 0.25),
            "median": percentile(per_channel, 0.5),
            "p75": percentile(per_channel, 0.75),
            "max": per_channel[-1],
            "histogram": bucket_counts(per_channel, CHANNEL_DEPTH_BUCKETS),
        },
        "age_days": {
            "min": round(ages[0], 1),
            "median": round(percentile(ages, 0.5), 1),
            "max": round(ages[-1], 1),
            "histogram": bucket_counts(ages, AGE_BUCKETS),
        },
        "view_count": {
            "min": views[0],
            "median": percentile(views, 0.5),
            "max": views[-1],
        },
        "categories": category_rows,
    }

    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    with open(OUTPUT_PATH, "w") as handle:
        json.dump(shape, handle, indent=2)

    print(f"Saved dataset shape -> {OUTPUT_PATH}")
    for entry in funnel:
        print(f"  {entry['id']:18} {entry['videos']:6} videos  {entry['channels']:3} channels")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
