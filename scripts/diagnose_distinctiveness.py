"""Does a thumbnail's *departure from its channel's own template* predict?

    uv run python scripts/diagnose_distinctiveness.py

The label is a within-channel median split, so a feature that barely moves
inside a channel cannot discriminate no matter how well it correlates with
performance across channels. Every one of the 34 shipped features is an
absolute measurement (``brightness_mean = 0.42``), and on a channel with a
locked thumbnail template most of them are near-constant. That is a structural
reason the model could be starved rather than merely weak.

This builds the relative parameterisation the label implies: how far does this
thumbnail sit from what this channel usually does? The centroid is **causal** —
built only from uploads published before the video in question — so it is
information a creator genuinely has at upload time, and it never sees the
future.

The non-causal arm exists to answer a different question. ``docs/next-collection-run.md``
flags the temporal-artifact worry: if the label tracks within-channel style
drift over time, the model is reading a clock, not packaging. Comparing a
trailing centroid against a whole-channel centroid separates those. If only the
non-causal arm works, the "signal" is drift.

Diagnostic only. Reads the sealed artifacts, writes to ``artifacts/diagnostics/``,
and never touches ``artifacts/models/`` or ``artifacts/reports/``.
"""

import json
import os
import sys
import time
from datetime import datetime
from typing import Any, Dict, List, Tuple

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from _diagnostic_data import load_sealed_rows

from thumbnail_signal.features import FEATURE_NAMES
from thumbnail_signal.model.gates import (
    channel_auc,
    hierarchical_bootstrap,
    macro_channel_auc,
)

OUTPUT_DIR = "artifacts/diagnostics"
OUTPUT_PATH = os.path.join(OUTPUT_DIR, "distinctiveness.json")

N_SPLITS = 5
# A centroid over fewer than this many prior uploads is too noisy to be a
# meaningful "what this channel usually does".
MIN_PRIOR = 5
# Recent uploads define the current template; a channel's look from four years
# ago is not what today's video is departing from.
TRAILING_WINDOW = 20
# Trailing standard deviations go to zero on templated channels, so deviations
# are clipped rather than allowed to explode.
MAX_Z = 5.0
EPS = 1e-6
FINAL_RESAMPLES = 1000


def channel_order(records: List[Dict[str, Any]], groups: np.ndarray) -> Dict[str, np.ndarray]:
    """Row indices for each channel, sorted by publication time."""
    order: Dict[str, List[int]] = {}
    for i, record in enumerate(records):
        order.setdefault(str(groups[i]), []).append(i)

    return {
        channel: np.array(
            sorted(idx, key=lambda i: records[i]["published_at"]), dtype=int
        )
        for channel, idx in order.items()
    }


def build_relative(
    X: np.ndarray, records: List[Dict[str, Any]], groups: np.ndarray
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Causal and non-causal channel-relative views of every row.

    Returns ``(keep, Z_trailing, Z_full, summaries)`` where ``keep`` is the row
    mask for videos with enough prior uploads. ``Z_*`` are per-feature deviations
    in units of the channel's own spread; ``summaries`` are scalar distance
    measures against the trailing centroid.
    """
    n_rows, n_features = X.shape
    Z_trailing = np.zeros((n_rows, n_features))
    Z_full = np.zeros((n_rows, n_features))
    summaries = np.zeros((n_rows, 4))
    keep = np.zeros(n_rows, dtype=bool)

    # Standardise globally first so L2 distances weight features comparably.
    Xg = StandardScaler().fit_transform(X)

    for channel, idx in channel_order(records, groups).items():
        Xc = Xg[idx]
        full_mean = Xc.mean(axis=0)
        full_std = Xc.std(axis=0) + EPS

        for position, row in enumerate(idx):
            if position < MIN_PRIOR:
                continue

            window = Xc[max(0, position - TRAILING_WINDOW) : position]
            trail_mean = window.mean(axis=0)
            trail_std = window.std(axis=0) + EPS

            delta = Xg[row] - trail_mean
            z_trail = np.clip(delta / trail_std, -MAX_Z, MAX_Z)

            Z_trailing[row] = z_trail
            Z_full[row] = np.clip((Xg[row] - full_mean) / full_std, -MAX_Z, MAX_Z)

            norm_row = np.linalg.norm(Xg[row])
            norm_trail = np.linalg.norm(trail_mean)
            cosine = (
                float(Xg[row] @ trail_mean / (norm_row * norm_trail + EPS))
                if norm_row > EPS and norm_trail > EPS
                else 0.0
            )

            summaries[row] = [
                np.linalg.norm(delta),          # raw distance from the template
                1.0 - cosine,                    # angular departure
                float(np.abs(z_trail).mean()),   # typical per-feature surprise
                float(np.abs(z_trail).max()),    # the single most unusual feature
            ]
            keep[row] = True

    return keep, Z_trailing, Z_full, summaries


SUMMARY_NAMES = [
    "dev_l2_trailing",
    "dev_cosine_trailing",
    "dev_mean_abs_z_trailing",
    "dev_max_abs_z_trailing",
]


def paired_delta_bootstrap(
    scores_a: np.ndarray,
    scores_b: np.ndarray,
    y: np.ndarray,
    groups: np.ndarray,
    *,
    resamples: int = 1000,
    seed: int = 20260726,
) -> Tuple[float, float, float]:
    """CI on the *difference* between two arms, resampling channels once.

    Two overlapping marginal CIs do not mean two arms are indistinguishable:
    both arms are scored on the same rows and the same folds, so their errors
    are strongly correlated and the difference is estimated far more precisely
    than either level. Resampling the same channels for both arms preserves
    that pairing.
    """
    rng = np.random.default_rng(seed)
    channels = np.unique(groups)
    index_by_channel = {c: np.flatnonzero(groups == c) for c in channels}

    deltas = []
    for _ in range(resamples):
        drawn = rng.choice(channels, size=len(channels), replace=True)
        per_a, per_b = [], []
        for channel in drawn:
            idx = index_by_channel[channel]
            resampled = rng.choice(idx, size=len(idx), replace=True)
            auc_a = channel_auc(scores_a[resampled], y[resampled])
            auc_b = channel_auc(scores_b[resampled], y[resampled])
            if auc_a is not None and auc_b is not None:
                per_a.append(auc_a)
                per_b.append(auc_b)
        if per_a:
            deltas.append(np.mean(per_b) - np.mean(per_a))

    array = np.array(deltas)
    return (
        float(array.mean()),
        float(np.percentile(array, 2.5)),
        float(np.percentile(array, 97.5)),
    )


def recency_probe(
    records: List[Dict[str, Any]],
    groups: np.ndarray,
    y: np.ndarray,
    keep: np.ndarray,
) -> Dict[str, Any]:
    """Can upload order alone predict the label?

    The most direct form of the temporal-artifact worry. Labels come from
    residuals of ``log1p(views) ~ log1p(age)`` fitted per channel; if that
    regression leaves age structure behind, then how recent a video is would by
    itself separate the classes, and the model could be rewarded for reading a
    clock. A macro AUC near 0.5 here means there is no clock to read.
    """
    position = np.zeros(len(records))
    for _channel, idx in channel_order(records, groups).items():
        for rank, row in enumerate(idx):
            position[row] = rank / max(1, len(idx) - 1)

    age = np.array([r["age_days"] for r in records])

    out = {}
    for name, signal in (("upload_position", position), ("age_days", age)):
        macro, _ = macro_channel_auc(signal[keep], y[keep], groups[keep])
        # Direction is arbitrary for a raw signal; report the stronger side.
        out[name] = round(float(max(macro, 1.0 - macro)), 4)
    return out


def oof_predictions(X: np.ndarray, y: np.ndarray, groups: np.ndarray) -> np.ndarray:
    predictions = np.zeros(len(y), dtype=np.float64)
    for train_idx, test_idx in GroupKFold(n_splits=N_SPLITS).split(X, y, groups):
        scaler = StandardScaler().fit(X[train_idx])
        estimator = LogisticRegression(C=0.25, max_iter=2000, solver="lbfgs")
        estimator.fit(scaler.transform(X[train_idx]), y[train_idx])
        predictions[test_idx] = estimator.predict_proba(scaler.transform(X[test_idx]))[:, 1]
    return predictions


def main() -> int:
    X, y, groups, _views, records, sealed = load_sealed_rows()
    print(f"Sealed run {sealed['trained_at']}")
    print(f"Matrix {X.shape}, {len(np.unique(groups))} channels")
    print(f"Published macro channel AUC {sealed['macro_channel_auc']} (G6 bar 0.58)\n")

    print(
        f"Building channel-relative views "
        f"(min {MIN_PRIOR} prior uploads, trailing window {TRAILING_WINDOW})..."
    )
    start = time.time()
    keep, Z_trailing, Z_full, summaries = build_relative(X, records, groups)
    print(
        f"  kept {keep.sum():,} of {len(y):,} rows "
        f"({100 * keep.sum() / len(y):.1f}%) in {time.time() - start:.0f}s"
    )

    Xk, yk, gk = X[keep], y[keep], groups[keep]
    Zt, Zf, Sk = Z_trailing[keep], Z_full[keep], summaries[keep]
    print(f"  subset: {Xk.shape}, {len(np.unique(gk))} channels, pos rate {yk.mean():.4f}\n")

    # How much do the shipped features actually move inside a channel? This is
    # the premise of the whole experiment, so it gets measured rather than
    # assumed.
    within = []
    for i, name in enumerate(FEATURE_NAMES):
        overall = X[:, i].std() + EPS
        per_channel = [X[groups == c, i].std() for c in np.unique(groups)]
        within.append(
            {"feature": name, "within_channel_std_ratio": round(float(np.mean(per_channel) / overall), 4)}
        )
    within.sort(key=lambda r: r["within_channel_std_ratio"])
    print("Least within-channel variation (ratio of mean per-channel std to overall std):")
    for row in within[:5]:
        print(f"  {row['feature']:26} {row['within_channel_std_ratio']:.3f}")
    print(
        f"  median across all 34 features: "
        f"{np.median([r['within_channel_std_ratio'] for r in within]):.3f}\n"
    )

    arms: List[Dict[str, Any]] = [
        {
            "name": "A. baseline 34 absolute (same subset)",
            "matrix": Xk,
            "causal": True,
            "note": "reference arm — the shipped features on the reduced row set",
        },
        {
            "name": "B. absolute + 4 scalar distinctiveness",
            "matrix": np.hstack([Xk, Sk]),
            "causal": True,
            "note": "how far from the channel template, as summary distances",
        },
        {
            "name": "C. 34 trailing-relative only (causal)",
            "matrix": Zt,
            "causal": True,
            "note": "the label's own parameterisation: per-feature departure from template",
        },
        {
            "name": "D. absolute + trailing-relative (causal)",
            "matrix": np.hstack([Xk, Zt]),
            "causal": True,
            "note": "both views together",
        },
        {
            "name": "E. 34 full-channel-relative (NON-causal)",
            "matrix": Zf,
            "causal": False,
            "note": "temporal-artifact probe — uses future uploads, not shippable",
        },
        {
            "name": "F. absolute + full-channel-relative (NON-causal)",
            "matrix": np.hstack([Xk, Zf]),
            "causal": False,
            "note": "temporal-artifact probe — uses future uploads, not shippable",
        },
    ]

    print(f"{'arm':<44} {'macro':>7} {'pooled':>7} {'feat':>5}")
    print("-" * 66)
    results: List[Dict[str, Any]] = []
    for arm in arms:
        scores = oof_predictions(arm["matrix"], yk, gk)
        macro, per_channel = macro_channel_auc(scores, yk, gk)
        pooled = float(roc_auc_score(yk, scores))
        results.append(
            {
                "name": arm["name"],
                "causal": arm["causal"],
                "note": arm["note"],
                "n_features": int(arm["matrix"].shape[1]),
                "macro_channel_auc": round(macro, 4),
                "pooled_auc": round(pooled, 4),
                "channels_above_chance": int(sum(1 for a in per_channel if a > 0.5)),
                "channels_evaluated": len(per_channel),
                "_scores": scores,
            }
        )
        print(f"{arm['name']:<44} {macro:>7.4f} {pooled:>7.4f} {arm['matrix'].shape[1]:>5}")

    baseline = results[0]
    shippable = [r for r in results if r["causal"]]
    best = max(shippable, key=lambda r: r["macro_channel_auc"])

    print(f"\nBootstrapping CI95 ({FINAL_RESAMPLES} resamples)...")
    for entry in (baseline, best):
        if "ci95" in entry:
            continue
        lower, upper = hierarchical_bootstrap(
            entry["_scores"], yk, gk, resamples=FINAL_RESAMPLES
        )
        entry["ci95"] = [round(lower, 4), round(upper, 4)]
        entry["g6_pass"] = bool(entry["macro_channel_auc"] >= 0.58 and lower > 0.5)
        print(
            f"  {entry['name']:<44} {entry['macro_channel_auc']:.4f} "
            f"CI {lower:.4f}-{upper:.4f}  G6 {'PASS' if entry['g6_pass'] else 'FAIL'}"
        )

    delta = best["macro_channel_auc"] - baseline["macro_channel_auc"]
    print(f"\nBest causal arm: {best['name']}")
    print(f"  {best['macro_channel_auc']:.4f} vs baseline {baseline['macro_channel_auc']:.4f} (delta {delta:+.4f})")
    print(f"  gap remaining to the 0.58 G6 bar: {0.58 - best['macro_channel_auc']:+.4f}")

    print("\nPaired bootstrap on the delta (same channels drawn for both arms):")
    mean_delta, delta_lo, delta_hi = paired_delta_bootstrap(
        baseline["_scores"], best["_scores"], yk, gk, resamples=FINAL_RESAMPLES
    )
    delta_significant = delta_lo > 0.0
    print(
        f"  best causal - baseline: {mean_delta:+.4f} "
        f"CI95 {delta_lo:+.4f} to {delta_hi:+.4f} "
        f"{'(excludes zero)' if delta_significant else '(includes zero)'}"
    )

    non_causal = max((r for r in results if not r["causal"]), key=lambda r: r["macro_channel_auc"])
    nc_delta, nc_lo, nc_hi = paired_delta_bootstrap(
        best["_scores"], non_causal["_scores"], yk, gk, resamples=FINAL_RESAMPLES
    )
    print("\nTemporal-artifact probe")
    print(
        f"  best non-causal {non_causal['macro_channel_auc']:.4f} vs best causal "
        f"{best['macro_channel_auc']:.4f}"
    )
    print(
        f"  paired delta {nc_delta:+.4f} CI95 {nc_lo:+.4f} to {nc_hi:+.4f} "
        f"{'(excludes zero — seeing the future helps)' if nc_lo > 0 else '(includes zero — no drift advantage)'}"
    )

    recency = recency_probe(records, groups, y, keep)
    print("  upload order as a predictor on its own (0.5 = no clock to read):")
    for name, value in recency.items():
        print(f"    {name:18} macro channel AUC {value:.4f}")

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    with open(OUTPUT_PATH, "w") as handle:
        json.dump(
            {
                "note": "Diagnostic only — not a release run. artifacts/models and "
                        "artifacts/reports are untouched by this script.",
                "generated_at": datetime.now().astimezone().isoformat(),
                "anchored_to_trained_at": sealed["trained_at"],
                "sealed_macro_channel_auc": sealed["macro_channel_auc"],
                "construction": {
                    "min_prior_uploads": MIN_PRIOR,
                    "trailing_window": TRAILING_WINDOW,
                    "max_abs_z": MAX_Z,
                    "rows_kept": int(keep.sum()),
                    "rows_total": int(len(y)),
                    "channels": int(len(np.unique(gk))),
                    "summary_features": SUMMARY_NAMES,
                },
                "within_channel_variation": within,
                "arms": [{k: v for k, v in r.items() if k != "_scores"} for r in results],
                "best_causal_arm": best["name"],
                "delta_vs_baseline": round(delta, 4),
                "paired_delta_vs_baseline": {
                    "mean": round(mean_delta, 4),
                    "ci95": [round(delta_lo, 4), round(delta_hi, 4)],
                    "excludes_zero": bool(delta_significant),
                },
                "temporal_artifact_probe": {
                    "best_causal": best["macro_channel_auc"],
                    "best_non_causal": non_causal["macro_channel_auc"],
                    "paired_delta_mean": round(nc_delta, 4),
                    "paired_delta_ci95": [round(nc_lo, 4), round(nc_hi, 4)],
                    "non_causal_advantage": bool(nc_lo > 0),
                    "order_alone_macro_auc": recency,
                },
                "gap_to_g6": round(0.58 - best["macro_channel_auc"], 4),
            },
            handle,
            indent=2,
        )
    print(f"\nSaved -> {OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
