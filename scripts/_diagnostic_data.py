"""Shared loader for diagnostics that need the sealed run's feature matrix.

``diagnose_audience_effect.py`` only needs ``X``, ``y``, ``groups`` and views,
all of which live in the cache. The distinctiveness work needs more than that —
it has to know each row's ``video_id`` and ``published_at`` to build a causal
trailing window — and the cache does not store them.

Rather than re-extract 42,488 thumbnails to recover the ordering, this module
replays the labelling step against the sealed ``trained_at`` and filters to
rows with a cached thumbnail, which is exactly what ``train_model.build_matrix``
did. The reconstruction is then *verified* against the cache: if the replayed
``y`` and ``groups`` do not match element-for-element, the alignment is wrong
and every downstream number would be silently attached to the wrong video, so
the loader raises instead of returning.

Read-only. Nothing here writes to ``artifacts/``.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from typing import Any, Dict, List, Tuple

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from thumbnail_signal.model import labels as labelling

ENRICHED_PATH = "artifacts/data/enriched_videos.json"
METRICS_PATH = "artifacts/models/metrics.json"
THUMBNAIL_DIR = "artifacts/thumbnails"
CACHE_PATH = "artifacts/diagnostics/feature-cache.npz"


class AlignmentError(RuntimeError):
    """The replayed row order does not match the sealed feature cache."""


def load_sealed_rows() -> Tuple[
    np.ndarray, np.ndarray, np.ndarray, np.ndarray, List[Dict[str, Any]], Dict[str, Any]
]:
    """Return ``(X, y, groups, views, records, sealed_metrics)``, all aligned.

    ``records[i]`` is the video whose features are ``X[i]``.
    """
    sealed = json.load(open(METRICS_PATH))

    if not os.path.exists(CACHE_PATH):
        raise FileNotFoundError(
            f"{CACHE_PATH} not found. Run scripts/diagnose_audience_effect.py once "
            "to build it (~15 min, no API quota)."
        )

    cached = np.load(CACHE_PATH, allow_pickle=True)
    cached_at = str(cached["trained_at"]) if "trained_at" in cached else None
    if cached_at != sealed["trained_at"]:
        raise AlignmentError(
            f"Feature cache was built for trained_at {cached_at or 'unknown'} but the "
            f"sealed run is {sealed['trained_at']}. Re-run "
            "scripts/diagnose_audience_effect.py to rebuild it."
        )

    X = cached["X"]
    y = cached["y"]
    groups = cached["groups"]
    views = cached["views"]

    # Replay the labelling exactly as train_model.py did, anchored to the sealed
    # run so ages — and therefore eligibility — resolve identically.
    trained_at = datetime.fromisoformat(sealed["trained_at"])
    videos = json.load(open(ENRICHED_PATH))
    labelled = labelling.assign_labels(videos, now=trained_at)

    records = [
        video
        for video in labelled
        if os.path.exists(os.path.join(THUMBNAIL_DIR, f"{video['video_id']}.jpg"))
    ]

    if len(records) != len(y):
        raise AlignmentError(
            f"Replayed {len(records)} rows but the cache holds {len(y)}. The data "
            "files have moved on from the sealed run."
        )

    replayed_y = np.array([v["label"] for v in records])
    replayed_groups = np.array([v["channel_id"] for v in records])
    if not np.array_equal(replayed_y, y):
        raise AlignmentError("Replayed labels do not match the cached labels.")
    if not np.array_equal(replayed_groups, groups.astype(replayed_groups.dtype)):
        raise AlignmentError("Replayed channel ids do not match the cached groups.")

    return X, y, groups, views, records, sealed


def check_baseline(macro_auc: float, sealed: Dict[str, Any], label: str = "baseline") -> None:
    """Warn loudly if a reproduction of the sealed configuration has drifted.

    Every sweep below is read as a delta against the published 0.5486. If the
    baseline arm does not reproduce that number, the deltas describe a different
    dataset than the one on the methodology page.
    """
    expected = sealed["macro_channel_auc"]
    if abs(macro_auc - expected) > 5e-4:
        print(
            f"\nWARNING: {label} macro AUC {macro_auc:.4f} does not reproduce the "
            f"sealed {expected}. Treat every delta below as unreliable.\n",
            file=sys.stderr,
        )
