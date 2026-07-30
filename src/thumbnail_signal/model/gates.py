"""Release gates G5, G6, G8, and G9 as specified in spec v3.2 §14.

The gates decide which product branch ships (§1.4). They operate on *macro
channel* statistics — the unweighted mean of per-channel AUCs — not on pooled
AUC. The distinction matters: pooled AUC lets a handful of large channels carry
the score, while the macro statistic asks whether the model works on a typical
channel, which is the claim the product makes.

Confidence bounds come from a hierarchical bootstrap that resamples channels
first and videos within channels second, because videos inside one channel are
not independent observations.
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

import numpy as np

BOOTSTRAP_RESAMPLES = 1000
PERMUTATION_RUNS = 100
PERMUTATION_SEED = 17

# §14.7 / §14.10
MACRO_AUC_THRESHOLD = 0.58
LOWER_BOUND_THRESHOLD = 0.50
# §14.9
MAX_ECE = 0.10


def channel_auc(scores: np.ndarray, y: np.ndarray) -> float | None:
    """AUC within a single channel, equivalently its pairwise accuracy."""
    positives = scores[y == 1]
    negatives = scores[y == 0]
    if len(positives) == 0 or len(negatives) == 0:
        return None
    comparison = positives[:, None] - negatives[None, :]
    return float(((comparison > 0).sum() + 0.5 * (comparison == 0).sum()) / comparison.size)


def macro_channel_auc(
    scores: np.ndarray, y: np.ndarray, groups: np.ndarray
) -> Tuple[float, List[float]]:
    """Unweighted mean of per-channel AUCs, plus the per-channel values."""
    per_channel = []
    for channel in np.unique(groups):
        mask = groups == channel
        auc = channel_auc(scores[mask], y[mask])
        if auc is not None:
            per_channel.append(auc)
    return (float(np.mean(per_channel)) if per_channel else 0.5), per_channel


def hierarchical_bootstrap(
    scores: np.ndarray,
    y: np.ndarray,
    groups: np.ndarray,
    *,
    resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = 20260726,
) -> Tuple[float, float]:
    """95% interval on macro channel AUC, resampling channels then videos."""
    rng = np.random.default_rng(seed)
    channels = np.unique(groups)
    index_by_channel = {c: np.flatnonzero(groups == c) for c in channels}

    estimates = []
    for _ in range(resamples):
        drawn = rng.choice(channels, size=len(channels), replace=True)
        per_channel = []
        for channel in drawn:
            idx = index_by_channel[channel]
            resampled = rng.choice(idx, size=len(idx), replace=True)
            auc = channel_auc(scores[resampled], y[resampled])
            if auc is not None:
                per_channel.append(auc)
        if per_channel:
            estimates.append(np.mean(per_channel))

    if not estimates:
        return 0.5, 0.5
    return float(np.percentile(estimates, 2.5)), float(np.percentile(estimates, 97.5))


def expected_calibration_error(
    probabilities: np.ndarray, y: np.ndarray, bins: int = 10
) -> float:
    """Standard binned ECE over predicted probabilities."""
    edges = np.linspace(0.0, 1.0, bins + 1)
    error = 0.0
    for i in range(bins):
        lower, upper = edges[i], edges[i + 1]
        mask = (probabilities > lower) & (probabilities <= upper)
        if i == 0:
            mask |= probabilities <= lower
        if not mask.any():
            continue
        weight = mask.mean()
        error += weight * abs(y[mask].mean() - probabilities[mask].mean())
    return float(error)


def run_permutation_test(
    X: np.ndarray,
    y: np.ndarray,
    groups: np.ndarray,
    kind: str,
    *,
    runs: int = PERMUTATION_RUNS,
) -> Dict[str, Any]:
    """G5 — refit on labels shuffled within channel, preserving class counts.

    If the observed score sits inside the permutation distribution, whatever
    the model learned is an artefact of the split rather than signal. Shuffling
    *within* channel (not globally) also preserves each channel's class
    balance, so the null keeps the same structure as the real problem.
    """
    from thumbnail_signal.model.train import cross_val_predict_grouped

    rng = np.random.default_rng(PERMUTATION_SEED)
    channels = np.unique(groups)
    null_scores = []

    for _ in range(runs):
        shuffled = y.copy()
        for channel in channels:
            idx = np.flatnonzero(groups == channel)
            shuffled[idx] = rng.permutation(y[idx])
        predictions = cross_val_predict_grouped(X, shuffled, groups, kind)
        macro, _ = macro_channel_auc(predictions, shuffled, groups)
        null_scores.append(macro)

    null = np.array(null_scores)
    return {
        "runs": runs,
        "permutation_mean": round(float(null.mean()), 4),
        "permutation_p99": round(float(np.percentile(null, 99)), 4),
        "permutation_std": round(float(null.std()), 4),
        "null_scores": [round(float(s), 4) for s in null],
    }


def evaluate_gates(
    oof_raw: np.ndarray,
    oof_calibrated: np.ndarray,
    y: np.ndarray,
    groups: np.ndarray,
    permutation: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    """Evaluate the gates that govern which product branch ships."""
    macro, per_channel = macro_channel_auc(oof_raw, y, groups)
    lower, upper = hierarchical_bootstrap(oof_raw, y, groups)

    g6_pass = macro >= MACRO_AUC_THRESHOLD and lower > LOWER_BOUND_THRESHOLD

    ece = expected_calibration_error(oof_calibrated, y)
    prior = float(y.mean())
    brier = float(np.mean((oof_calibrated - y) ** 2))
    constant_brier = float(np.mean((prior - y) ** 2))
    g8_pass = ece <= MAX_ECE and brier < constant_brier

    # G9 uses the same macro pairwise statistic; per-channel AUC and per-channel
    # pairwise accuracy are the same quantity.
    g9_pass = macro >= MACRO_AUC_THRESHOLD and lower > LOWER_BOUND_THRESHOLD and ece <= MAX_ECE

    g5: Dict[str, Any] = {"evaluated": False}
    if permutation:
        g5 = {
            "evaluated": True,
            "runs": permutation["runs"],
            "permutation_mean": permutation["permutation_mean"],
            "permutation_p99": permutation["permutation_p99"],
            "observed_macro_auc": round(macro, 4),
            "observed_exceeds_p99": bool(macro > permutation["permutation_p99"]),
            "mean_within_null_band": bool(
                0.48 <= permutation["permutation_mean"] <= 0.52
            ),
        }
        g5["pass"] = bool(g5["observed_exceeds_p99"] and g5["mean_within_null_band"])

    return {
        "macro_channel_auc": round(macro, 4),
        "macro_channel_auc_ci95": [round(lower, 4), round(upper, 4)],
        "channels_evaluated": len(per_channel),
        "channels_above_chance": int(sum(1 for a in per_channel if a > 0.5)),
        "expected_calibration_error": round(ece, 4),
        "calibrated_brier_score": round(brier, 4),
        "constant_prior_brier_score": round(constant_brier, 4),
        "G5_label_permutation": g5,
        "G6_predictive_utility": {
            "pass": bool(g6_pass),
            "criterion": f"macro channel AUC >= {MACRO_AUC_THRESHOLD} and lower 95% bound > {LOWER_BOUND_THRESHOLD}",
            "macro_channel_auc": round(macro, 4),
            "lower_bound": round(lower, 4),
        },
        "G8_calibration": {
            "pass": bool(g8_pass),
            "criterion": f"ECE <= {MAX_ECE} and Brier better than constant prior",
            "ece": round(ece, 4),
            "brier": round(brier, 4),
            "constant_prior_brier": round(constant_brier, 4),
        },
        "G9_pairwise": {
            "pass": bool(g9_pass),
            "criterion": f"macro channel pairwise AUC >= {MACRO_AUC_THRESHOLD}, lower 95% bound > {LOWER_BOUND_THRESHOLD}, ECE <= {MAX_ECE}",
            "macro_pairwise_auc": round(macro, 4),
            "lower_bound": round(lower, 4),
        },
        # §1.4: predictive branch requires G6; pairwise compare requires G9.
        "release_status": "APPROVED_PREDICTIVE" if g6_pass else "DIAGNOSTIC_ONLY",
        "candidate_scoring_enabled": bool(g6_pass),
        "pairwise_compare_enabled": bool(g6_pass and g9_pass),
        "per_channel_auc": [round(a, 4) for a in sorted(per_channel)],
    }
