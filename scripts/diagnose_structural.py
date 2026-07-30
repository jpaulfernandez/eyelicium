"""Do structural measurements clear the pre-registered bar?

    uv run python scripts/diagnose_structural.py

Requires ``scripts/extract_structural.py`` to have populated the cache.

**Pre-registered before the result was seen** (see the session that produced
``docs/feature-ceiling-findings.md``): the structural block must move macro
channel AUC by **at least +0.015 with a paired CI excluding zero**. Below that,
the conclusion is that G6 does not fall to feature engineering and the work
commits to the measurement-style product instead.

The rule is written down here rather than decided afterwards because two
previous predictions in this project were wrong in the optimistic direction, and
a threshold chosen after seeing the number is not a threshold.

Also reports **per-feature univariate AUC**, which is the first draft of the
per-principle effect table the rubric product needs: whether "faces help" or
"one dominant focal point helps" replicates on 42,488 thumbnails, one principle
at a time.

Diagnostic only. Reads sealed artifacts, writes to ``artifacts/diagnostics/``.
"""

import json
import os
import sys
from datetime import datetime
from typing import Any, Dict, List

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from _diagnostic_data import check_baseline, load_sealed_rows
from diagnose_distinctiveness import build_relative, paired_delta_bootstrap

from thumbnail_signal.features import FEATURE_NAMES
from thumbnail_signal.features.structural import STRUCTURAL_FEATURE_NAMES
from thumbnail_signal.model.gates import hierarchical_bootstrap, macro_channel_auc

OUTPUT_DIR = "artifacts/diagnostics"
OUTPUT_PATH = os.path.join(OUTPUT_DIR, "structural.json")
CACHE_PATH = os.path.join(OUTPUT_DIR, "structural-cache.npz")

N_SPLITS = 5
FINAL_RESAMPLES = 1000

# Pre-registered decision rule.
REQUIRED_DELTA = 0.015

# Features that need an ONNX detector; the rest are pure OpenCV/numpy.
TIER2_PREFIXES = ("face_", "textd_")


def oof_predictions(X: np.ndarray, y: np.ndarray, groups: np.ndarray) -> np.ndarray:
    predictions = np.zeros(len(y), dtype=np.float64)
    for train_idx, test_idx in GroupKFold(n_splits=N_SPLITS).split(X, y, groups):
        scaler = StandardScaler().fit(X[train_idx])
        estimator = LogisticRegression(C=0.25, max_iter=2000, solver="lbfgs")
        estimator.fit(scaler.transform(X[train_idx]), y[train_idx])
        predictions[test_idx] = estimator.predict_proba(scaler.transform(X[test_idx]))[:, 1]
    return predictions


def evaluate_arm(
    name: str, matrix: np.ndarray, y: np.ndarray, groups: np.ndarray, note: str = ""
) -> Dict[str, Any]:
    scores = oof_predictions(matrix, y, groups)
    macro, per_channel = macro_channel_auc(scores, y, groups)
    entry = {
        "name": name,
        "note": note,
        "n_features": int(matrix.shape[1]),
        "macro_channel_auc": round(macro, 4),
        "pooled_auc": round(float(roc_auc_score(y, scores)), 4),
        "channels_above_chance": int(sum(1 for a in per_channel if a > 0.5)),
        "channels_evaluated": len(per_channel),
        "_scores": scores,
    }
    print(f"{name:<46} {macro:>7.4f} {entry['pooled_auc']:>7.4f} {matrix.shape[1]:>5}")
    return entry


def univariate_table(
    S: np.ndarray, y: np.ndarray, groups: np.ndarray, names: List[str]
) -> List[Dict[str, Any]]:
    """Macro channel AUC of each feature used alone, as a ranking signal.

    Direction is arbitrary for a raw measurement, so the reported figure is the
    stronger orientation and ``higher_is_better`` records which way it ran.
    """
    table = []
    for i, name in enumerate(names):
        macro, _ = macro_channel_auc(S[:, i], y, groups)
        table.append(
            {
                "feature": name,
                "univariate_macro_auc": round(float(max(macro, 1.0 - macro)), 4),
                "higher_is_better": bool(macro >= 0.5),
            }
        )
    table.sort(key=lambda r: -r["univariate_macro_auc"])
    return table


def main() -> int:
    if not os.path.exists(CACHE_PATH):
        print(
            f"{CACHE_PATH} not found. Run scripts/extract_structural.py first "
            "(~45 min, no API quota).",
            file=sys.stderr,
        )
        return 1

    X, y, groups, _views, records, sealed = load_sealed_rows()
    cached = np.load(CACHE_PATH, allow_pickle=True)
    if str(cached["trained_at"]) != sealed["trained_at"]:
        print(
            f"Structural cache was built for {cached['trained_at']} but the sealed run "
            f"is {sealed['trained_at']}. Re-run scripts/extract_structural.py.",
            file=sys.stderr,
        )
        return 1

    S = cached["S"]
    if len(S) != len(y):
        print(f"Structural cache has {len(S)} rows, expected {len(y)}.", file=sys.stderr)
        return 1

    print(f"Sealed run {sealed['trained_at']}")
    print(f"Base {X.shape}, structural {S.shape}, {len(np.unique(groups))} channels")
    print(f"Published macro channel AUC {sealed['macro_channel_auc']} (G6 bar 0.58)")
    print(f"Pre-registered bar for this experiment: +{REQUIRED_DELTA:.3f} paired, CI excluding zero\n")

    tier1_idx = [
        i for i, n in enumerate(STRUCTURAL_FEATURE_NAMES)
        if not n.startswith(TIER2_PREFIXES)
    ]
    tier2_idx = [
        i for i, n in enumerate(STRUCTURAL_FEATURE_NAMES)
        if n.startswith(TIER2_PREFIXES)
    ]

    print(f"{'arm':<46} {'macro':>7} {'pooled':>7} {'feat':>5}")
    print("-" * 68)
    arms = [
        evaluate_arm("A. baseline 34 (reference)", X, y, groups, "the shipped features"),
        evaluate_arm("B. structural only (24)", S, y, groups, "no original features"),
        evaluate_arm("C. Tier-1 structural only", S[:, tier1_idx], y, groups,
                     "saliency/figure-ground/legibility, no detectors"),
        evaluate_arm("D. Tier-2 detector only", S[:, tier2_idx], y, groups,
                     "faces + text detection only"),
        evaluate_arm("E. baseline + structural", np.hstack([X, S]), y, groups,
                     "the arm the pre-registered rule judges"),
    ]
    check_baseline(arms[0]["macro_channel_auc"], sealed, label="baseline reference arm")

    baseline, combined = arms[0], arms[4]

    print(f"\nBootstrapping CI95 ({FINAL_RESAMPLES} resamples)...")
    for entry in (baseline, combined):
        lower, upper = hierarchical_bootstrap(
            entry["_scores"], y, groups, resamples=FINAL_RESAMPLES
        )
        entry["ci95"] = [round(lower, 4), round(upper, 4)]
        entry["g6_pass"] = bool(entry["macro_channel_auc"] >= 0.58 and lower > 0.5)
        print(
            f"  {entry['name']:<46} {entry['macro_channel_auc']:.4f} "
            f"CI {lower:.4f}-{upper:.4f}  G6 {'PASS' if entry['g6_pass'] else 'FAIL'}"
        )

    mean_delta, delta_lo, delta_hi = paired_delta_bootstrap(
        baseline["_scores"], combined["_scores"], y, groups, resamples=FINAL_RESAMPLES
    )
    excludes_zero = delta_lo > 0.0
    meets_bar = bool(mean_delta >= REQUIRED_DELTA and excludes_zero)

    print("\nPaired delta, structural block vs baseline:")
    print(
        f"  {mean_delta:+.4f}  CI95 {delta_lo:+.4f} to {delta_hi:+.4f} "
        f"{'(excludes zero)' if excludes_zero else '(includes zero)'}"
    )
    print(f"\nPRE-REGISTERED RULE: delta >= +{REQUIRED_DELTA:.3f} and CI excludes zero")
    print(f"  RESULT: {'MET — continue pursuing G6' if meets_bar else 'NOT MET — stop chasing G6'}")
    print(f"  gap remaining to the 0.58 bar: {0.58 - combined['macro_channel_auc']:+.4f}")

    # The everything arm, on the reduced subset the causal window allows.
    print("\nAdding channel-relative distinctiveness (reduced row subset):")
    keep, Z_trailing, _Z_full, summaries = build_relative(X, records, groups)
    Xk, Sk, yk, gk = X[keep], S[keep], y[keep], groups[keep]
    Zk, Uk = Z_trailing[keep], summaries[keep]
    print(f"  {keep.sum():,} of {len(y):,} rows")
    print(f"\n{'arm':<46} {'macro':>7} {'pooled':>7} {'feat':>5}")
    print("-" * 68)
    subset_arms = [
        evaluate_arm("F. baseline (same subset)", Xk, yk, gk),
        evaluate_arm("G. baseline + structural + distinctiveness",
                     np.hstack([Xk, Sk, Zk, Uk]), yk, gk, "everything built so far"),
    ]
    everything_delta, ev_lo, ev_hi = paired_delta_bootstrap(
        subset_arms[0]["_scores"], subset_arms[1]["_scores"], yk, gk,
        resamples=FINAL_RESAMPLES,
    )
    print(
        f"\n  everything vs baseline: {everything_delta:+.4f} "
        f"CI95 {ev_lo:+.4f} to {ev_hi:+.4f} "
        f"{'(excludes zero)' if ev_lo > 0 else '(includes zero)'}"
    )

    univariate = univariate_table(S, y, groups, list(STRUCTURAL_FEATURE_NAMES))
    print("\nStrongest individual structural measurements (used alone):")
    for row in univariate[:10]:
        arrow = "higher" if row["higher_is_better"] else "lower"
        print(f"  {row['feature']:<30} {row['univariate_macro_auc']:.4f}  ({arrow} is better)")

    baseline_univariate = univariate_table(X, y, groups, list(FEATURE_NAMES))
    print(f"\n  best original feature for comparison: "
          f"{baseline_univariate[0]['feature']} "
          f"{baseline_univariate[0]['univariate_macro_auc']:.4f}")

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    with open(OUTPUT_PATH, "w") as handle:
        json.dump(
            {
                "note": "Diagnostic only — not a release run. artifacts/models and "
                        "artifacts/reports are untouched by this script.",
                "generated_at": datetime.now().astimezone().isoformat(),
                "anchored_to_trained_at": sealed["trained_at"],
                "sealed_macro_channel_auc": sealed["macro_channel_auc"],
                "pre_registered_rule": {
                    "required_delta": REQUIRED_DELTA,
                    "criterion": "paired delta >= +0.015 with CI95 excluding zero",
                    "observed_delta": round(mean_delta, 4),
                    "ci95": [round(delta_lo, 4), round(delta_hi, 4)],
                    "excludes_zero": bool(excludes_zero),
                    "met": meets_bar,
                },
                "arms": [{k: v for k, v in a.items() if k != "_scores"} for a in arms],
                "subset_arms": [
                    {k: v for k, v in a.items() if k != "_scores"} for a in subset_arms
                ],
                "everything_delta": {
                    "mean": round(everything_delta, 4),
                    "ci95": [round(ev_lo, 4), round(ev_hi, 4)],
                    "excludes_zero": bool(ev_lo > 0),
                },
                "gap_to_g6": round(0.58 - combined["macro_channel_auc"], 4),
                "univariate_structural": univariate,
                "univariate_baseline": baseline_univariate,
            },
            handle,
            indent=2,
        )
    print(f"\nSaved -> {OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
