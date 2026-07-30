"""Serialisation and inference wrapper for the trained scorer.

The bundle is the single contract between training and serving: it carries the
fitted estimator, the scaler, the calibrator, and the exact feature ordering
used at fit time. ``ScorerBundle.load`` refuses a bundle whose feature names do
not match the current extractor, so a change to ``FEATURE_NAMES`` fails loudly
at startup instead of silently feeding the model shuffled columns.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Dict, List

import joblib
import numpy as np

from thumbnail_signal.features import FEATURE_NAMES, extract_features, feature_vector

DEFAULT_BUNDLE_PATH = os.path.join("artifacts", "models", "scorer.joblib")


class PlattCalibrator:
    """Map raw scores onto calibrated probabilities via a 1-D logistic fit.

    Platt scaling rather than isotonic: isotonic needs more data than the ~800
    labelled videos available here and would fit the step structure of the
    out-of-fold predictions themselves.
    """

    def __init__(self) -> None:
        self.slope: float = 1.0
        self.intercept: float = 0.0

    def fit(self, raw: np.ndarray, labels: np.ndarray) -> "PlattCalibrator":
        from sklearn.linear_model import LogisticRegression

        model = LogisticRegression(C=1e6, solver="lbfgs")
        model.fit(np.asarray(raw).reshape(-1, 1), np.asarray(labels))
        self.slope = float(model.coef_[0][0])
        self.intercept = float(model.intercept_[0])
        return self

    def predict(self, raw: np.ndarray) -> np.ndarray:
        logits = self.slope * np.asarray(raw, dtype=np.float64) + self.intercept
        return 1.0 / (1.0 + np.exp(-np.clip(logits, -30.0, 30.0)))


@dataclass
class ScorerBundle:
    """A fitted thumbnail scorer plus everything needed to reproduce its input."""

    estimator: Any
    scaler: Any
    calibrator: Any
    feature_names: List[str]
    metrics: Dict[str, Any]
    metadata: Dict[str, Any]

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def save(self, path: str = DEFAULT_BUNDLE_PATH) -> str:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        joblib.dump(
            {
                "estimator": self.estimator,
                "scaler": self.scaler,
                "calibrator": self.calibrator,
                "feature_names": self.feature_names,
                "metrics": self.metrics,
                "metadata": self.metadata,
            },
            path,
        )
        return path

    @classmethod
    def load(cls, path: str = DEFAULT_BUNDLE_PATH) -> "ScorerBundle":
        payload = joblib.load(path)
        bundle = cls(
            estimator=payload["estimator"],
            scaler=payload["scaler"],
            calibrator=payload["calibrator"],
            feature_names=payload["feature_names"],
            metrics=payload.get("metrics", {}),
            metadata=payload.get("metadata", {}),
        )
        if bundle.feature_names != FEATURE_NAMES:
            raise ValueError(
                "Feature mismatch between bundle and extractor: the bundle was "
                f"fitted on {len(bundle.feature_names)} features "
                f"({bundle.feature_names[:3]}...) but the extractor now produces "
                f"{len(FEATURE_NAMES)} ({FEATURE_NAMES[:3]}...). Retrain with "
                "scripts/train_model.py."
            )
        return bundle

    # ------------------------------------------------------------------
    # Inference
    # ------------------------------------------------------------------

    @property
    def model_version(self) -> str:
        return str(self.metadata.get("model_version", "unknown"))

    def score_matrix(self, matrix: np.ndarray) -> np.ndarray:
        """Calibrated probability of out-performing the channel baseline."""
        scaled = self.scaler.transform(matrix)
        raw = self.estimator.predict_proba(scaled)[:, 1]
        if self.calibrator is not None:
            return self.calibrator.predict(raw)
        return raw

    def score_features(self, features: Dict[str, float]) -> float:
        vector = feature_vector(features).reshape(1, -1)
        return float(self.score_matrix(vector)[0])

    def score(self, image_bgr: np.ndarray, title: str) -> tuple[float, Dict[str, float]]:
        """Score one candidate, returning the probability and its features."""
        features = extract_features(image_bgr, title)
        return self.score_features(features), features

    def feature_contributions(self, features: Dict[str, float]) -> Dict[str, float]:
        """Signed per-feature push on this candidate's score.

        For the linear model this is exact rather than an approximation: the
        log-odds are the sum of ``coefficient x standardised value`` plus the
        intercept, so each term is precisely how much that measurement moved
        the result. Positive means it pushed toward out-performing.

        Values are relative to an average video, because standardising
        subtracts the training mean — so "helps" reads as "higher than typical
        on a measurement that tends to go with out-performing".

        Returns an empty dict for estimators without linear coefficients; the
        caller must fall back to channel-history comparison.
        """
        if not hasattr(self.estimator, "coef_"):
            return {}

        vector = feature_vector(features).reshape(1, -1)
        standardised = self.scaler.transform(vector)[0]
        coefficients = self.estimator.coef_[0]
        return {
            name: float(coefficients[i] * standardised[i])
            for i, name in enumerate(self.feature_names)
        }
