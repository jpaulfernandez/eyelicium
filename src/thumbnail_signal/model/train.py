"""Model fitting and honest held-out evaluation.

Every number this module reports comes from predictions made on channels the
model did not see during fitting. Folds are split by channel with GroupKFold,
never randomly by video: videos from one channel share a creator, a topic, and
a thumbnail template, so a random split would let the model memorise a
channel's look and report an accuracy it cannot reproduce on a new creator.
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler

N_SPLITS = 5
RANDOM_STATE = 20260726


def build_estimator(kind: str) -> Any:
    """Construct one of the candidate estimators.

    Capacity is kept deliberately low across the board — a few hundred
    labelled videos does not support a deep model, and the alternative is a
    validation curve that looks good only because it memorised the folds.
    """
    if kind == "logistic":
        return LogisticRegression(C=0.25, max_iter=2000, solver="lbfgs")
    if kind == "lightgbm":
        import lightgbm as lgb

        return lgb.LGBMClassifier(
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
        )
    raise ValueError(f"Unknown estimator kind: {kind}")


def cross_val_predict_grouped(
    X: np.ndarray, y: np.ndarray, groups: np.ndarray, kind: str
) -> np.ndarray:
    """Out-of-fold probabilities, with the scaler refit inside each fold."""
    predictions = np.zeros(len(y), dtype=np.float64)
    splitter = GroupKFold(n_splits=N_SPLITS)

    for train_idx, test_idx in splitter.split(X, y, groups):
        scaler = StandardScaler().fit(X[train_idx])
        estimator = build_estimator(kind)
        estimator.fit(scaler.transform(X[train_idx]), y[train_idx])
        predictions[test_idx] = estimator.predict_proba(scaler.transform(X[test_idx]))[:, 1]

    return predictions


def pairwise_accuracy(
    scores: np.ndarray, y: np.ndarray, groups: np.ndarray
) -> Tuple[float, int]:
    """Share of within-channel outperformer/underperformer pairs ranked right.

    This is the metric the Compare feature actually rests on: given two
    thumbnails from the same channel, how often does the model put the one
    that really did better on top? Ties count as half, matching the AUC
    convention. Pairs are never formed across channels.
    """
    correct = 0.0
    total = 0

    for channel in np.unique(groups):
        mask = groups == channel
        positives = scores[mask][y[mask] == 1]
        negatives = scores[mask][y[mask] == 0]
        if len(positives) == 0 or len(negatives) == 0:
            continue
        comparison = positives[:, None] - negatives[None, :]
        correct += float((comparison > 0).sum() + 0.5 * (comparison == 0).sum())
        total += comparison.size

    return (correct / total if total else 0.5), total


def evaluate(
    X: np.ndarray,
    y: np.ndarray,
    groups: np.ndarray,
    kind: str,
) -> Dict[str, Any]:
    """Full out-of-fold evaluation for one estimator kind."""
    from thumbnail_signal.model.bundle import PlattCalibrator

    raw = cross_val_predict_grouped(X, y, groups, kind)
    calibrated = PlattCalibrator().fit(raw, y).predict(raw)

    accuracy, pair_count = pairwise_accuracy(raw, y, groups)

    return {
        "estimator": kind,
        "auc": round(float(roc_auc_score(y, raw)), 4),
        "pairwise_accuracy": round(float(accuracy), 4),
        "pairwise_comparisons": int(pair_count),
        "brier_score": round(float(brier_score_loss(y, calibrated)), 4),
        "n_videos": int(len(y)),
        "n_channels": int(len(np.unique(groups))),
        "oof_predictions": raw,
    }


def fit_final(
    X: np.ndarray, y: np.ndarray, groups: np.ndarray, kind: str
) -> Tuple[Any, Any, Any]:
    """Refit on all data; calibrate on out-of-fold scores, never on in-fold ones.

    Calibrating against the final model's own training predictions would fit an
    over-confident curve, so the Platt parameters come from the grouped CV
    predictions computed above.
    """
    from thumbnail_signal.model.bundle import PlattCalibrator

    oof = cross_val_predict_grouped(X, y, groups, kind)
    calibrator = PlattCalibrator().fit(oof, y)

    scaler = StandardScaler().fit(X)
    estimator = build_estimator(kind)
    estimator.fit(scaler.transform(X), y)

    return estimator, scaler, calibrator


def feature_importance(
    estimator: Any, scaler: Any, feature_names: List[str]
) -> List[Dict[str, Any]]:
    """Rank features by the estimator's own notion of importance."""
    if hasattr(estimator, "coef_"):
        # Inputs are standardised, so coefficient magnitude is comparable
        # across features directly.
        weights = np.abs(estimator.coef_[0])
        signed = estimator.coef_[0]
    elif hasattr(estimator, "feature_importances_"):
        weights = np.asarray(estimator.feature_importances_, dtype=np.float64)
        signed = weights
    else:
        return []

    order = np.argsort(weights)[::-1]
    return [
        {
            "feature": feature_names[i],
            "weight": round(float(signed[i]), 4),
        }
        for i in order
    ]
