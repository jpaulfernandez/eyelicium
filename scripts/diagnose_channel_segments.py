"""Which channels does the model actually work on?

    uv run python scripts/diagnose_channel_segments.py

274 of 413 channels score above chance, so performance is not uniform. If some
identifiable segment is genuinely better predicted, that is a legitimate product
scope — "this works for channels like yours" — rather than a blanket claim that
averages a working case with a broken one.

The central hypothesis here is mechanical rather than editorial: **a channel
whose thumbnails barely vary gives the model nothing to discriminate.** Under a
within-channel median split, a locked template means the positives and negatives
look identical, and per-channel AUC should collapse toward 0.5 no matter how good
the features are. If that holds, it bounds what any feature work can achieve on
templated channels and identifies where the product genuinely applies.

Channel size was already tested (``diagnose_audience_effect.py``, Spearman
−0.014) and is included only as a reference line.

Diagnostic only. Reads the sealed artifacts, writes to ``artifacts/diagnostics/``.
"""

import json
import os
import sys
from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, List, Tuple

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from _diagnostic_data import check_baseline, load_sealed_rows

from thumbnail_signal.model.gates import (
    channel_auc,
    hierarchical_bootstrap,
    macro_channel_auc,
)

OUTPUT_DIR = "artifacts/diagnostics"
OUTPUT_PATH = os.path.join(OUTPUT_DIR, "channel-segments.json")
ENRICHED_PATH = "artifacts/data/enriched_videos.json"

N_SPLITS = 5
MIN_SEGMENT_CHANNELS = 15
SEGMENT_RESAMPLES = 1000


def spearman(a: np.ndarray, b: np.ndarray) -> float:
    ra = np.argsort(np.argsort(a)).astype(float)
    rb = np.argsort(np.argsort(b)).astype(float)
    ra -= ra.mean()
    rb -= rb.mean()
    return float((ra @ rb) / np.sqrt((ra @ ra) * (rb @ rb)))


def independent_gap_ci(
    band_a: List[Dict[str, Any]],
    band_b: List[Dict[str, Any]],
    *,
    resamples: int = SEGMENT_RESAMPLES,
    seed: int = 20260726,
) -> Tuple[float, float, float]:
    """CI on ``mean(b) - mean(a)`` for two disjoint sets of channels.

    Terciles contain different channels, so unlike the paired arm comparisons
    elsewhere these are independent samples and each is resampled separately.
    Checking whether two marginal intervals overlap is a **conservative** test
    that can call a real difference non-significant, so the difference gets its
    own interval.
    """
    rng = np.random.default_rng(seed)
    a = np.array([r["auc"] for r in band_a])
    b = np.array([r["auc"] for r in band_b])

    deltas = [
        rng.choice(b, size=len(b), replace=True).mean()
        - rng.choice(a, size=len(a), replace=True).mean()
        for _ in range(resamples)
    ]
    array = np.array(deltas)
    return (
        float(array.mean()),
        float(np.percentile(array, 2.5)),
        float(np.percentile(array, 97.5)),
    )


def max_category_permutation(
    rows: List[Dict[str, Any]],
    observed_max: float,
    min_size: int,
    *,
    runs: int = 1000,
    seed: int = 20260726,
) -> Dict[str, Any]:
    """How high would the best-looking category get by chance alone?

    The top category was chosen *after* seeing all nine, so its point estimate is
    the maximum of nine noisy means and is biased upward by selection. Shuffling
    the category labels across channels while keeping the group sizes fixed gives
    the null distribution of that maximum, which is the quantity to compare
    against — not the null for one category picked in advance.
    """
    rng = np.random.default_rng(seed)
    aucs = np.array([r["auc"] for r in rows])
    sizes = [
        len(band)
        for band in defaultdict(
            list,
            {
                name: [r for r in rows if r["category"] == name]
                for name in {r["category"] for r in rows}
            },
        ).values()
        if len(band) >= min_size
    ]

    null_max = []
    for _ in range(runs):
        shuffled = rng.permutation(aucs)
        cursor = 0
        means = []
        for size in sizes:
            means.append(shuffled[cursor : cursor + size].mean())
            cursor += size
        null_max.append(max(means))

    null = np.array(null_max)
    return {
        "runs": runs,
        "null_max_mean": round(float(null.mean()), 4),
        "null_max_p95": round(float(np.percentile(null, 95)), 4),
        "observed_max": round(observed_max, 4),
        "p_value": round(float((null >= observed_max).mean()), 4),
    }


def oof_predictions(X: np.ndarray, y: np.ndarray, groups: np.ndarray) -> np.ndarray:
    predictions = np.zeros(len(y), dtype=np.float64)
    for train_idx, test_idx in GroupKFold(n_splits=N_SPLITS).split(X, y, groups):
        scaler = StandardScaler().fit(X[train_idx])
        estimator = LogisticRegression(C=0.25, max_iter=2000, solver="lbfgs")
        estimator.fit(scaler.transform(X[train_idx]), y[train_idx])
        predictions[test_idx] = estimator.predict_proba(scaler.transform(X[test_idx]))[:, 1]
    return predictions


def tercile_report(
    rows: List[Dict[str, Any]],
    key: str,
    label: str,
    scores: np.ndarray,
    y: np.ndarray,
    groups: np.ndarray,
) -> Dict[str, Any]:
    """Mean per-channel AUC in the bottom, middle and top third of some variable."""
    ranked = sorted(rows, key=lambda r: r[key])
    third = len(ranked) // 3
    bands = {
        "low": ranked[:third],
        "mid": ranked[third : 2 * third],
        "high": ranked[2 * third :],
    }

    summary = {}
    for name, band in bands.items():
        members = {r["channel"] for r in band}
        mask = np.array([str(g) in members for g in groups])
        lower, upper = hierarchical_bootstrap(
            scores[mask], y[mask], groups[mask], resamples=SEGMENT_RESAMPLES
        )
        summary[name] = {
            "n": len(band),
            "mean_auc": round(float(np.mean([r["auc"] for r in band])), 4),
            "ci95": [round(lower, 4), round(upper, 4)],
            f"median_{key}": round(float(np.median([r[key] for r in band])), 4),
        }

    rho = spearman(
        np.array([r[key] for r in rows]), np.array([r["auc"] for r in rows])
    )
    gap = summary["high"]["mean_auc"] - summary["low"]["mean_auc"]
    # Do the outer terciles actually separate, or do their intervals overlap?
    separated = bool(
        summary["high"]["ci95"][0] > summary["low"]["ci95"][1]
        or summary["low"]["ci95"][0] > summary["high"]["ci95"][1]
    )
    print(f"\n{label}  (Spearman rho {rho:+.3f}, high-low gap {gap:+.4f})")
    for name in ("low", "mid", "high"):
        entry = summary[name]
        print(
            f"  {name:<5} n={entry['n']:>3}  mean AUC {entry['mean_auc']:.4f}  "
            f"CI {entry['ci95'][0]:.4f}-{entry['ci95'][1]:.4f}  "
            f"median {key} {entry[f'median_{key}']}"
        )
    gap_mean, gap_lo, gap_hi = independent_gap_ci(bands["low"], bands["high"])
    gap_significant = gap_lo > 0.0 or gap_hi < 0.0
    print(
        f"  high - low: {gap_mean:+.4f} CI95 {gap_lo:+.4f} to {gap_hi:+.4f} "
        f"{'(excludes zero)' if gap_significant else '(includes zero)'}"
        f"   [marginal intervals {'do not overlap' if separated else 'overlap'}]"
    )
    return {"variable": key, "label": label, "spearman": round(rho, 4),
            "high_minus_low": round(gap, 4),
            "marginal_intervals_separated": separated,
            "gap_ci95": [round(gap_lo, 4), round(gap_hi, 4)],
            "gap_excludes_zero": gap_significant,
            "bands": summary}


def main() -> int:
    X, y, groups, views, records, sealed = load_sealed_rows()
    print(f"Sealed run {sealed['trained_at']}")
    print(f"Matrix {X.shape}, {len(np.unique(groups))} channels\n")

    scores = oof_predictions(X, y, groups)
    macro, _ = macro_channel_auc(scores, y, groups)
    check_baseline(macro, sealed, label="segment-diagnostic reference arm")
    print(f"Reproduced macro channel AUC {macro:.4f} (sealed {sealed['macro_channel_auc']})")

    # Channel-level provenance tag. Note this is the discovery query that first
    # surfaced the channel, stamped onto all its uploads — not a per-video
    # content taxonomy. It is constant within a channel by construction.
    category_of: Dict[str, str] = {}
    title_of: Dict[str, str] = {}
    for video in json.load(open(ENRICHED_PATH)):
        category_of.setdefault(video["channel_id"], str(video.get("category")))
        title_of.setdefault(video["channel_id"], video.get("channel_title"))

    # Standardise once so "how much do this channel's thumbnails vary" is
    # comparable across channels.
    Xs = StandardScaler().fit_transform(X)

    rows: List[Dict[str, Any]] = []
    for channel in np.unique(groups):
        mask = groups == channel
        auc = channel_auc(scores[mask], y[mask])
        if auc is None:
            continue
        rows.append(
            {
                "channel": str(channel),
                "title": title_of.get(str(channel)),
                "category": category_of.get(str(channel), "None"),
                "auc": float(auc),
                "videos": int(mask.sum()),
                "median_views": float(np.median(views[mask])),
                # Mean per-feature spread inside the channel: low means a
                # locked visual template.
                "template_variance": float(np.mean(Xs[mask].std(axis=0))),
            }
        )

    print(f"\n{len(rows)} channels evaluated, "
          f"{sum(1 for r in rows if r['auc'] > 0.5)} above chance")

    segments = [
        tercile_report(rows, "template_variance",
                       "By how much the channel's thumbnails vary (the hypothesis)",
                       scores, y, groups),
        tercile_report(rows, "median_views", "By channel size (reference — already tested)",
                       scores, y, groups),
        tercile_report(rows, "videos", "By number of uploads collected",
                       scores, y, groups),
    ]

    by_category: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_category[row["category"]].append(row)

    print("\nBy discovery-provenance tag (NOT a content taxonomy — see "
          "scripts/discover_channels.py:186)")
    print("  Segments are small and the ranking is chosen post hoc across "
          f"{sum(1 for b in by_category.values() if len(b) >= MIN_SEGMENT_CHANNELS)} "
          "candidates, so read the interval, not the point estimate.")
    category_rows = []
    for name, band in sorted(
        by_category.items(), key=lambda kv: -float(np.mean([r["auc"] for r in kv[1]]))
    ):
        if len(band) < MIN_SEGMENT_CHANNELS:
            continue
        mean_auc = float(np.mean([r["auc"] for r in band]))
        members = {r["channel"] for r in band}
        mask = np.array([str(g) in members for g in groups])
        lower, upper = hierarchical_bootstrap(
            scores[mask], y[mask], groups[mask], resamples=SEGMENT_RESAMPLES
        )
        clears = bool(mean_auc >= 0.58 and lower > 0.5)
        category_rows.append(
            {
                "category": name,
                "channels": len(band),
                "mean_auc": round(mean_auc, 4),
                "ci95": [round(lower, 4), round(upper, 4)],
                "clears_g6_bar": clears,
            }
        )
        print(
            f"  {name:<20} n={len(band):>3}  mean AUC {mean_auc:.4f}  "
            f"CI {lower:.4f}-{upper:.4f}{'  CLEARS 0.58' if clears else ''}"
        )

    selection = max_category_permutation(
        rows, max(r["mean_auc"] for r in category_rows), MIN_SEGMENT_CHANNELS
    )
    print(
        f"\nSelection check — best-of-{len(category_rows)} against a label-shuffled null:"
    )
    print(
        f"  observed max {selection['observed_max']:.4f} vs null max "
        f"mean {selection['null_max_mean']:.4f}, p95 {selection['null_max_p95']:.4f} "
        f"-> p = {selection['p_value']:.3f}"
    )

    best = max(segments, key=lambda s: abs(s["high_minus_low"]))
    print(
        f"\nStrongest segmentation: {best['label']} "
        f"(gap {best['high_minus_low']:+.4f}, rho {best['spearman']:+.3f})"
    )

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    with open(OUTPUT_PATH, "w") as handle:
        json.dump(
            {
                "note": "Diagnostic only — not a release run. artifacts/models and "
                        "artifacts/reports are untouched by this script.",
                "generated_at": datetime.now().astimezone().isoformat(),
                "anchored_to_trained_at": sealed["trained_at"],
                "reproduced_macro_channel_auc": round(macro, 4),
                "channels_evaluated": len(rows),
                "channels_above_chance": sum(1 for r in rows if r["auc"] > 0.5),
                "segments": segments,
                "by_provenance_tag": category_rows,
                "provenance_selection_check": selection,
                "per_channel": sorted(rows, key=lambda r: -r["auc"]),
            },
            handle,
            indent=2,
        )
    print(f"\nSaved -> {OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
