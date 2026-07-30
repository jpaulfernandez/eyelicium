"""Does the macro AUC depend on how big the channels are?

    uv run python scripts/diagnose_audience_effect.py

Macro channel AUC weights every channel equally, so a channel whose videos get
nine views counts as much as one with four million. This script re-evaluates the
sealed dataset at a series of minimum-audience thresholds and reports the
per-channel AUC against channel size.

Diagnostic only. It reads the sealed artifacts and writes to
``artifacts/diagnostics/`` — never to ``artifacts/models/`` or
``artifacts/reports/``, which the web app reads. Labelling is anchored to the
sealed run's ``trained_at``, so the threshold-0 row reproduces the published
numbers exactly; if it ever stops doing so, the dataset has drifted from the
sealed run and every other row is meaningless.
"""

import json
import os
import sys
import time
from datetime import datetime

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from thumbnail_signal.features import extract_features, feature_vector
from thumbnail_signal.model import labels as labelling
from thumbnail_signal.model.bundle import PlattCalibrator
from thumbnail_signal.model.gates import channel_auc, evaluate_gates
from thumbnail_signal.model.train import evaluate

ENRICHED_PATH = "artifacts/data/enriched_videos.json"
METRICS_PATH = "artifacts/models/metrics.json"
THUMBNAIL_DIR = "artifacts/thumbnails"
OUTPUT_DIR = "artifacts/diagnostics"
OUTPUT_PATH = os.path.join(OUTPUT_DIR, "audience-effect.json")
CACHE_PATH = os.path.join(OUTPUT_DIR, "feature-cache.npz")

THRESHOLDS = [0, 1_000, 5_000, 10_000]
MIN_CHANNELS = 10


def build_matrix():
    """Extract features exactly as train_model.py does, cached across runs.

    The cache is keyed on the sealed run's ``trained_at``. A collection run
    that adds channels leaves a cache that still loads cleanly but describes
    the previous dataset, which silently reports the old numbers against the
    new sealed metrics.
    """
    metrics = json.load(open(METRICS_PATH))
    trained_at = datetime.fromisoformat(metrics["trained_at"])

    if os.path.exists(CACHE_PATH):
        cached = np.load(CACHE_PATH, allow_pickle=True)
        cached_at = str(cached["trained_at"]) if "trained_at" in cached else None
        if cached_at == metrics["trained_at"]:
            print(f"Loaded cached features {cached['X'].shape}")
            return cached["X"], cached["y"], cached["groups"], cached["views"]
        print(
            f"Cache is stale (built for trained_at {cached_at or 'unknown'}, "
            f"sealed run is {metrics['trained_at']}) — re-extracting"
        )

    videos = json.load(open(ENRICHED_PATH))
    labelled = labelling.assign_labels(videos, now=trained_at)

    rows, kept = [], []
    start = time.time()
    for i, video in enumerate(labelled):
        image = cv2.imread(os.path.join(THUMBNAIL_DIR, f"{video['video_id']}.jpg"))
        if image is None:
            continue
        rows.append(feature_vector(extract_features(image, video["title"] or "")))
        kept.append(video)
        if (i + 1) % 1000 == 0:
            print(f"  {i + 1}/{len(labelled)} extracted ({time.time() - start:.0f}s)")

    X = np.vstack(rows)
    y = np.array([v["label"] for v in kept])
    groups = np.array([v["channel_id"] for v in kept])
    views = np.array([v["view_count"] for v in kept], dtype=np.float64)

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    np.savez(
        CACHE_PATH, X=X, y=y, groups=groups, views=views,
        trained_at=metrics["trained_at"],
    )
    print(f"Extracted {X.shape} in {time.time() - start:.0f}s")
    return X, y, groups, views


def per_channel_table(scores, y, groups, views, titles):
    """Per-channel AUC paired with channel identity — what gate-results drops."""
    out = []
    for channel in np.unique(groups):
        mask = groups == channel
        auc = channel_auc(scores[mask], y[mask])
        if auc is None:
            continue
        out.append(
            {
                "channel": str(channel),
                "title": titles.get(str(channel)),
                "auc": round(float(auc), 4),
                "videos": int(mask.sum()),
                "median_views": float(np.median(views[mask])),
            }
        )
    return out


def spearman(a, b):
    """Rank correlation, without pulling scipy in for one number."""
    ra = np.argsort(np.argsort(a)).astype(float)
    rb = np.argsort(np.argsort(b)).astype(float)
    ra -= ra.mean()
    rb -= rb.mean()
    return float((ra @ rb) / np.sqrt((ra @ ra) * (rb @ rb)))


def main() -> int:
    X, y, groups, views = build_matrix()

    titles = {}
    for video in json.load(open(ENRICHED_PATH)):
        titles.setdefault(video["channel_id"], video.get("channel_title"))

    median_views = {c: float(np.median(views[groups == c])) for c in np.unique(groups)}

    results = []
    baseline_channels = None

    print("\nRe-evaluating at each minimum-audience threshold:")
    for threshold in THRESHOLDS:
        keep = np.array([median_views[c] >= threshold for c in groups])
        Xs, ys, gs, vs = X[keep], y[keep], groups[keep], views[keep]
        if len(np.unique(gs)) < MIN_CHANNELS:
            print(f"  min median views {threshold:>6,}: too few channels, skipped")
            continue

        result = evaluate(Xs, ys, gs, "logistic")
        calibrated = (
            PlattCalibrator().fit(result["oof_predictions"], ys).predict(result["oof_predictions"])
        )
        gates = evaluate_gates(result["oof_predictions"], calibrated, ys, gs, None)

        if threshold == 0:
            baseline_channels = per_channel_table(result["oof_predictions"], ys, gs, vs, titles)

        results.append(
            {
                "min_median_views": threshold,
                "channels": gates["channels_evaluated"],
                "videos": int(len(ys)),
                "macro_channel_auc": gates["macro_channel_auc"],
                "ci95": gates["macro_channel_auc_ci95"],
                "channels_above_chance": gates["channels_above_chance"],
                "pooled_auc": result["auc"],
                "g6_pass": gates["G6_predictive_utility"]["pass"],
            }
        )
        row = results[-1]
        print(
            f"  min median views {threshold:>6,}: {row['channels']:>3} channels, "
            f"{row['videos']:>5,} videos  macro AUC {row['macro_channel_auc']:.4f} "
            f"CI {row['ci95'][0]:.4f}-{row['ci95'][1]:.4f}  "
            f"above chance {row['channels_above_chance']}/{row['channels']}"
        )

    sealed = json.load(open(METRICS_PATH))
    baseline = next((r for r in results if r["min_median_views"] == 0), None)
    if baseline and baseline["macro_channel_auc"] != sealed["macro_channel_auc"]:
        print(
            f"\nWARNING: threshold-0 macro AUC {baseline['macro_channel_auc']} does not match "
            f"the sealed {sealed['macro_channel_auc']}. The dataset has drifted from the "
            "sealed run; treat every row above as unreliable.",
            file=sys.stderr,
        )

    sizes = np.array([c["median_views"] for c in baseline_channels])
    aucs = np.array([c["auc"] for c in baseline_channels])
    rho = spearman(np.log1p(sizes), aucs)
    ranked = sorted(baseline_channels, key=lambda c: c["median_views"])
    third = len(ranked) // 3
    small = float(np.mean([c["auc"] for c in ranked[:third]]))
    large = float(np.mean([c["auc"] for c in ranked[-third:]]))

    print(f"\nPer-channel AUC vs channel size: Spearman rho {rho:+.3f}")
    print(f"  smallest third  mean per-channel AUC {small:.4f}  (n={third})")
    print(f"  largest third   mean per-channel AUC {large:.4f}  (n={third})")

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    with open(OUTPUT_PATH, "w") as handle:
        json.dump(
            {
                "note": "Diagnostic only — not a release run. artifacts/models and "
                        "artifacts/reports are untouched by this script.",
                "generated_at": datetime.now().astimezone().isoformat(),
                "anchored_to_trained_at": sealed["trained_at"],
                "thresholds": results,
                "spearman_logviews_vs_channel_auc": round(rho, 4),
                "smallest_third_mean_auc": round(small, 4),
                "largest_third_mean_auc": round(large, 4),
                "baseline_per_channel": ranked,
            },
            handle,
            indent=2,
        )
    print(f"\nSaved diagnostic -> {OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
