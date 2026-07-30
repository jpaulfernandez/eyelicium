"""Human first-look attention model.

This package is intentionally separate from the fixed V5 design rubric.  It
uses survey choices as its target and never consumes CTR, views, or watch-time
labels.
"""

from thumbnail_signal.attention.model import (
    AttentionArtifactError,
    compare_candidates,
    model_status,
    score_candidate,
)

__all__ = [
    "AttentionArtifactError",
    "compare_candidates",
    "model_status",
    "score_candidate",
]
