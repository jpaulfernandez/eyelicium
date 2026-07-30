"""Are the model's hyperparameters still right for a 42,488-video corpus?

    uv run python scripts/diagnose_hyperparameters.py

``train.build_estimator`` sets ``LogisticRegression(C=0.25)`` and a deliberately
tiny LightGBM (``num_leaves=7, max_depth=3, min_child_samples=30``). Those were
chosen when the labelled corpus was a few hundred videos, where that caution was
correct. The corpus is now 53x larger and nothing re-checked them.

This sweeps capacity against **macro channel AUC** — the statistic G6 actually
gates on — rather than pooled AUC, which is what ``train.evaluate`` reports and
which lets large channels carry the score.

Diagnostic only. Reads the sealed artifacts, writes to ``artifacts/diagnostics/``,
and never touches ``artifacts/models/`` or ``artifacts/reports/``.
"""

import json
import os
import sys
import time
from datetime import datetime
from typing import Any, Callable, Dict, List

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import PolynomialFeatures, StandardScaler

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from _diagnostic_data import check_baseline, load_sealed_rows

from thumbnail_signal.model.gates import (
    hierarchical_bootstrap,
    macro_channel_auc,
)

OUTPUT_DIR = "artifacts/diagnostics"
OUTPUT_PATH = os.path.join(OUTPUT_DIR, "hyperparameter-sweep.json")

N_SPLITS = 5
RANDOM_STATE = 20260726
# Full-precision bootstrap is reserved for the finalists; the sweep only needs
# enough resamples to tell a real gap from noise.
SWEEP_RESAMPLES = 200
FINAL_RESAMPLES = 1000


def _lgbm(**overrides: Any) -> Callable[[], Any]:
    def build() -> Any:
        import lightgbm as lgb

        params = dict(
            n_estimators=180,
            learning_rate=0.04,
            num_leaves=7,
            max_depth=3,
            min_child_samples=30,
            subsample=0.8,
            subsample_freq=1,
            colsample_bytree=0.7,
            reg_alpha=0.5,
            reg_lambda=2.0,
            random_state=RANDOM_STATE,
            verbosity=-1,
            n_jobs=-1,
        )
        params.update(overrides)
        return lgb.LGBMClassifier(**params)

    return build


def _logistic(**overrides: Any) -> Callable[[], Any]:
    def build() -> Any:
        params: Dict[str, Any] = dict(C=0.25, max_iter=2000, solver="lbfgs")
        params.update(overrides)
        return LogisticRegression(**params)

    return build


# ``expand`` runs inside each fold, fitted on train only, so a feature
# construction that learns from the data cannot leak across the split.
CONFIGS: List[Dict[str, Any]] = [
    # -- the shipped configuration, reproduced as the reference arm ----------
    {"name": "logistic C=0.25 (SHIPPED)", "build": _logistic(C=0.25), "family": "logistic"},
    # -- regularisation sweep ------------------------------------------------
    {"name": "logistic C=0.01", "build": _logistic(C=0.01), "family": "logistic"},
    {"name": "logistic C=0.05", "build": _logistic(C=0.05), "family": "logistic"},
    {"name": "logistic C=1.0", "build": _logistic(C=1.0), "family": "logistic"},
    {"name": "logistic C=4.0", "build": _logistic(C=4.0), "family": "logistic"},
    {"name": "logistic C=25.0", "build": _logistic(C=25.0), "family": "logistic"},
    # -- does the missing signal live in interactions? -----------------------
    {
        "name": "logistic C=1.0 + degree-2 interactions",
        "build": _logistic(C=1.0),
        "family": "logistic",
        "expand": "poly2",
    },
    # -- the shipped tree, then progressively more capacity -------------------
    {"name": "lightgbm leaves=7 depth=3 n=180 (SHIPPED)", "build": _lgbm(), "family": "lightgbm"},
    {
        "name": "lightgbm leaves=31 depth=-1 n=400",
        "build": _lgbm(num_leaves=31, max_depth=-1, n_estimators=400, min_child_samples=100),
        "family": "lightgbm",
    },
    {
        "name": "lightgbm leaves=63 depth=-1 n=800 lr=0.02",
        "build": _lgbm(
            num_leaves=63, max_depth=-1, n_estimators=800, learning_rate=0.02,
            min_child_samples=200, colsample_bytree=0.8,
        ),
        "family": "lightgbm",
    },
    {
        "name": "lightgbm leaves=127 depth=-1 n=1200 lr=0.02",
        "build": _lgbm(
            num_leaves=127, max_depth=-1, n_estimators=1200, learning_rate=0.02,
            min_child_samples=300, colsample_bytree=0.8, reg_lambda=5.0,
        ),
        "family": "lightgbm",
    },
    {
        "name": "lightgbm leaves=31 depth=-1 n=2000 lr=0.01",
        "build": _lgbm(
            num_leaves=31, max_depth=-1, n_estimators=2000, learning_rate=0.01,
            min_child_samples=100,
        ),
        "family": "lightgbm",
    },
]


def oof_predictions(
    X: np.ndarray,
    y: np.ndarray,
    groups: np.ndarray,
    build: Callable[[], Any],
    expand: str | None = None,
) -> np.ndarray:
    """Out-of-fold probabilities, scaler (and any expansion) refit per fold."""
    predictions = np.zeros(len(y), dtype=np.float64)
    splitter = GroupKFold(n_splits=N_SPLITS)

    for train_idx, test_idx in splitter.split(X, y, groups):
        X_train, X_test = X[train_idx], X[test_idx]

        if expand == "poly2":
            poly = PolynomialFeatures(degree=2, include_bias=False).fit(X_train)
            X_train, X_test = poly.transform(X_train), poly.transform(X_test)

        scaler = StandardScaler().fit(X_train)
        estimator = build()
        estimator.fit(scaler.transform(X_train), y[train_idx])
        predictions[test_idx] = estimator.predict_proba(scaler.transform(X_test))[:, 1]

    return predictions


def main() -> int:
    X, y, groups, _views, _records, sealed = load_sealed_rows()
    print(f"Sealed run {sealed['trained_at']}")
    print(f"Matrix {X.shape}, {len(np.unique(groups))} channels")
    print(f"Published macro channel AUC {sealed['macro_channel_auc']} (G6 bar 0.58)\n")

    results: List[Dict[str, Any]] = []
    print(f"{'configuration':<44} {'macro':>7} {'pooled':>7} {'sec':>6}")
    print("-" * 68)

    for config in CONFIGS:
        start = time.time()
        scores = oof_predictions(X, y, groups, config["build"], config.get("expand"))
        macro, per_channel = macro_channel_auc(scores, y, groups)
        pooled = float(roc_auc_score(y, scores))
        elapsed = time.time() - start

        results.append(
            {
                "name": config["name"],
                "family": config["family"],
                "expansion": config.get("expand"),
                "macro_channel_auc": round(macro, 4),
                "pooled_auc": round(pooled, 4),
                "channels_above_chance": int(sum(1 for a in per_channel if a > 0.5)),
                "channels_evaluated": len(per_channel),
                "seconds": round(elapsed, 1),
                "_scores": scores,
            }
        )
        print(f"{config['name']:<44} {macro:>7.4f} {pooled:>7.4f} {elapsed:>6.1f}")

        if config["name"].startswith("logistic C=0.25"):
            check_baseline(macro, sealed, label="logistic C=0.25 reference arm")

    ranked = sorted(results, key=lambda r: r["macro_channel_auc"], reverse=True)
    print(f"\nBootstrapping CI95 for the top 3 ({FINAL_RESAMPLES} resamples each)...")
    for entry in ranked[:3]:
        lower, upper = hierarchical_bootstrap(
            entry["_scores"], y, groups, resamples=FINAL_RESAMPLES
        )
        entry["ci95"] = [round(lower, 4), round(upper, 4)]
        entry["g6_pass"] = bool(entry["macro_channel_auc"] >= 0.58 and lower > 0.5)
        print(
            f"  {entry['name']:<44} {entry['macro_channel_auc']:.4f} "
            f"CI {lower:.4f}-{upper:.4f}  G6 {'PASS' if entry['g6_pass'] else 'FAIL'}"
        )

    baseline = next(r for r in results if r["name"].startswith("logistic C=0.25"))
    best = ranked[0]
    delta = best["macro_channel_auc"] - baseline["macro_channel_auc"]
    print(
        f"\nBest {best['name']} at {best['macro_channel_auc']:.4f} "
        f"vs shipped {baseline['macro_channel_auc']:.4f} (delta {delta:+.4f})"
    )
    print(f"Gap remaining to the 0.58 G6 bar: {0.58 - best['macro_channel_auc']:+.4f}")

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    with open(OUTPUT_PATH, "w") as handle:
        json.dump(
            {
                "note": "Diagnostic only — not a release run. artifacts/models and "
                        "artifacts/reports are untouched by this script.",
                "generated_at": datetime.now().astimezone().isoformat(),
                "anchored_to_trained_at": sealed["trained_at"],
                "sealed_macro_channel_auc": sealed["macro_channel_auc"],
                "metric": "macro channel AUC, GroupKFold(5) by channel_id, out-of-fold",
                "configurations": [
                    {k: v for k, v in r.items() if k != "_scores"} for r in results
                ],
                "best": best["name"],
                "best_macro_channel_auc": best["macro_channel_auc"],
                "delta_vs_shipped": round(delta, 4),
                "gap_to_g6": round(0.58 - best["macro_channel_auc"], 4),
            },
            handle,
            indent=2,
        )
    print(f"\nSaved -> {OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
