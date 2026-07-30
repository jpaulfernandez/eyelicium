"""Train the thumbnail scorer and record honest held-out metrics.

    uv run python scripts/train_model.py

Requires artifacts/data/enriched_videos.json (scripts/enrich_statistics.py) and
a populated artifacts/thumbnails/ cache (scripts/download_thumbnails.py).
"""

import json
import os
import sys
from datetime import datetime, timezone

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from thumbnail_signal.features import FEATURE_NAMES, extract_features, feature_vector
from thumbnail_signal.model import labels as labelling
from thumbnail_signal.model.bundle import PlattCalibrator, ScorerBundle
from thumbnail_signal.model.gates import evaluate_gates, run_permutation_test
from thumbnail_signal.model.train import evaluate, feature_importance, fit_final

ENRICHED_PATH = "artifacts/data/enriched_videos.json"
THUMBNAIL_DIR = "artifacts/thumbnails"
DATASET_PATH = "artifacts/data/training_set.json"
METRICS_PATH = "artifacts/models/metrics.json"
GATES_PATH = "artifacts/reports/gate-results.json"
MODEL_VERSION = "0.1.0-real"
# The permutation test refits the pipeline 100 times; skip it for quick loops.
RUN_PERMUTATION = os.environ.get("SKIP_PERMUTATION") != "1"


def build_matrix(labelled):
    """Extract features for every labelled video that has a cached thumbnail."""
    rows, kept = [], []
    for i, video in enumerate(labelled):
        path = os.path.join(THUMBNAIL_DIR, f"{video['video_id']}.jpg")
        image = cv2.imread(path)
        if image is None:
            continue
        features = extract_features(image, video["title"] or "")
        rows.append(feature_vector(features))
        kept.append(video)
        if (i + 1) % 200 == 0:
            print(f"    {i + 1}/{len(labelled)} extracted")
    return np.vstack(rows), kept


def main() -> int:
    with open(ENRICHED_PATH) as handle:
        videos = json.load(handle)
    print(f"Loaded {len(videos)} enriched videos")

    now = datetime.now(timezone.utc)
    labelled = labelling.assign_labels(videos, now=now)
    summary = labelling.summarize(labelled)
    print(
        f"Labelled {summary['videos']} videos across {summary['channels']} channels "
        f"(positive rate {summary['positive_rate']})"
    )

    print("Extracting features...")
    X, kept = build_matrix(labelled)
    y = np.array([v["label"] for v in kept])
    groups = np.array([v["channel_id"] for v in kept])
    print(f"  matrix {X.shape}, {len(np.unique(groups))} channels\n")

    print(f"Evaluating with GroupKFold(5) grouped by channel ({len(FEATURE_NAMES)} features)")
    results = {}
    for kind in ("logistic", "lightgbm"):
        result = evaluate(X, y, groups, kind)
        results[kind] = result
        print(
            f"  {kind:9} AUC {result['auc']:.4f} | pairwise {result['pairwise_accuracy']:.4f} "
            f"({result['pairwise_comparisons']} pairs) | Brier {result['brier_score']:.4f}"
        )

    # Ablations: how much of the signal is the image, and how much the title?
    title_idx = [i for i, n in enumerate(FEATURE_NAMES) if n.startswith("title_")]
    image_idx = [i for i, n in enumerate(FEATURE_NAMES) if not n.startswith("title_")]
    ablations = {}
    for name, idx in (("title_only", title_idx), ("image_only", image_idx)):
        sub = evaluate(X[:, idx], y, groups, "logistic")
        ablations[name] = {"auc": sub["auc"], "pairwise_accuracy": sub["pairwise_accuracy"]}
        print(f"  {name:11} (logistic) AUC {sub['auc']:.4f} | pairwise {sub['pairwise_accuracy']:.4f}")

    best_kind = max(results, key=lambda k: results[k]["auc"])
    best = results[best_kind]
    print(f"\nSelected: {best_kind} (held-out AUC {best['auc']:.4f})")

    permutation = None
    if RUN_PERMUTATION:
        print("\nG5 label permutation: refitting on 100 within-channel shuffles...")
        permutation = run_permutation_test(X, y, groups, best_kind)
        print(
            f"  null macro AUC mean {permutation['permutation_mean']:.4f} "
            f"(p99 {permutation['permutation_p99']:.4f})"
        )

    oof_raw = best["oof_predictions"]
    oof_calibrated = PlattCalibrator().fit(oof_raw, y).predict(oof_raw)
    gates = evaluate_gates(oof_raw, oof_calibrated, y, groups, permutation)

    print("\nRelease gates (spec v3.2 §14):")
    print(
        f"  macro channel AUC {gates['macro_channel_auc']:.4f} "
        f"CI95 {gates['macro_channel_auc_ci95']} "
        f"({gates['channels_above_chance']}/{gates['channels_evaluated']} channels above chance)"
    )
    for gate in ("G5_label_permutation", "G6_predictive_utility", "G8_calibration", "G9_pairwise"):
        entry = gates[gate]
        if not entry.get("evaluated", True):
            print(f"  {gate:24} SKIPPED")
            continue
        print(f"  {gate:24} {'PASS' if entry.get('pass') else 'FAIL'}  {entry.get('criterion', '')}")
    print(f"\n  release_status: {gates['release_status']}")
    print(f"  candidate scoring: {'enabled' if gates['candidate_scoring_enabled'] else 'DISABLED'}")
    print(f"  pairwise compare: {'enabled' if gates['pairwise_compare_enabled'] else 'DISABLED'}")

    estimator, scaler, calibrator = fit_final(X, y, groups, best_kind)
    importance = feature_importance(estimator, scaler, FEATURE_NAMES)
    print("\nTop features:")
    for entry in importance[:10]:
        print(f"  {entry['feature']:26} {entry['weight']:+.4f}")

    metrics = {
        "model_version": MODEL_VERSION,
        "trained_at": now.isoformat(),
        "dataset": summary,
        "evaluation": "GroupKFold(5) grouped by channel_id; all figures out-of-fold",
        "selected_estimator": best_kind,
        "auc": best["auc"],
        "pairwise_accuracy": best["pairwise_accuracy"],
        "pairwise_comparisons": best["pairwise_comparisons"],
        "calibrated_brier_score": best["brier_score"],
        "n_videos": best["n_videos"],
        "n_channels": best["n_channels"],
        "n_features": len(FEATURE_NAMES),
        "baseline_logistic_auc": results["logistic"]["auc"],
        "lightgbm_auc": results["lightgbm"]["auc"],
        "ablations": ablations,
        "feature_importance": importance[:15],
        "macro_channel_auc": gates["macro_channel_auc"],
        "macro_channel_auc_ci95": gates["macro_channel_auc_ci95"],
        "release_status": gates["release_status"],
        "candidate_scoring_enabled": gates["candidate_scoring_enabled"],
        "pairwise_compare_enabled": gates["pairwise_compare_enabled"],
    }

    bundle = ScorerBundle(
        estimator=estimator,
        scaler=scaler,
        calibrator=calibrator,
        feature_names=list(FEATURE_NAMES),
        metrics=metrics,
        metadata={
            "model_version": MODEL_VERSION,
            "trained_at": now.isoformat(),
            # The service reads these to decide which product branch to serve,
            # so the release decision travels with the weights it describes.
            "release_status": gates["release_status"],
            "candidate_scoring_enabled": gates["candidate_scoring_enabled"],
            "pairwise_compare_enabled": gates["pairwise_compare_enabled"],
            "macro_channel_auc": gates["macro_channel_auc"],
            "macro_channel_auc_ci95": gates["macro_channel_auc_ci95"],
        },
    )
    path = bundle.save()
    print(f"\nSaved model bundle -> {path}")

    with open(METRICS_PATH, "w") as handle:
        json.dump(metrics, handle, indent=2)
    print(f"Saved metrics      -> {METRICS_PATH}")

    os.makedirs(os.path.dirname(GATES_PATH), exist_ok=True)
    with open(GATES_PATH, "w") as handle:
        # The full null distribution is large; keep the summary in the report.
        json.dump({k: v for k, v in gates.items() if k != "per_channel_auc"}, handle, indent=2)
    print(f"Saved gate results -> {GATES_PATH}")

    with open(DATASET_PATH, "w") as handle:
        json.dump(
            [
                {k: v for k, v in video.items() if k != "description"}
                for video in kept
            ],
            handle,
            indent=2,
        )
    print(f"Saved training set -> {DATASET_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
