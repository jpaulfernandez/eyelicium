from __future__ import annotations

import numpy as np

from thumbnail_signal.service.v5_channel import _familiarity_percentile


def _unit(values: list[float]) -> np.ndarray:
    vector = np.asarray(values, dtype=np.float64)
    return vector / np.linalg.norm(vector)


def test_channel_familiarity_axis_places_matching_draft_to_the_right() -> None:
    recent = [
        _unit([1.00, 0.02, 0.00]),
        _unit([0.99, 0.05, 0.01]),
        _unit([0.98, -0.03, 0.02]),
        _unit([1.00, 0.01, -0.02]),
        _unit([0.97, 0.04, -0.01]),
    ]

    percentile, references = _familiarity_percentile(
        _unit([1.00, 0.01, 0.00]),
        recent,
    )

    assert len(references) == len(recent)
    assert percentile >= 75.0


def test_channel_familiarity_axis_places_different_draft_to_the_left() -> None:
    recent = [
        _unit([1.00, 0.02, 0.00]),
        _unit([0.99, 0.05, 0.01]),
        _unit([0.98, -0.03, 0.02]),
        _unit([1.00, 0.01, -0.02]),
        _unit([0.97, 0.04, -0.01]),
    ]

    percentile, _references = _familiarity_percentile(
        _unit([0.00, 1.00, 0.00]),
        recent,
    )

    assert percentile <= 25.0
