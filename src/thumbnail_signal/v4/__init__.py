"""Versioned v4 measurement and evaluation primitives.

V4 is intentionally separate from the fitted v3 bundle. Importing this package
cannot change the feature order, target, or release state used by v1.
"""

from thumbnail_signal.v4.labels import (
    MAX_HISTORY_UPLOADS,
    MIN_AGE_DAYS,
    MIN_DURATION_SECONDS,
    MIN_HISTORY_UPLOADS,
    build_causal_targets,
    performance_class,
)
from thumbnail_signal.v4.rubric import RubricEngine

__all__ = [
    "MAX_HISTORY_UPLOADS",
    "MIN_AGE_DAYS",
    "MIN_DURATION_SECONDS",
    "MIN_HISTORY_UPLOADS",
    "RubricEngine",
    "build_causal_targets",
    "performance_class",
]
