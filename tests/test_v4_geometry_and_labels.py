from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from thumbnail_signal.v4.evaluation import audit_chronological_leakage
from thumbnail_signal.v4.geometry import safe_zone_geometry
from thumbnail_signal.v4.labels import (
    build_causal_targets,
    performance_class_from_ratio,
)


def test_safe_zone_geometry_is_normalized_and_stable() -> None:
    first = safe_zone_geometry()
    second = safe_zone_geometry()
    assert first == {
        "content": {"x": 0.04, "y": 0.05, "width": 0.92, "height": 0.87},
        "duration_badge": {"x": 0.78, "y": 0.82, "width": 0.22, "height": 0.18},
    }
    first["content"]["x"] = 1.0
    assert second["content"]["x"] == 0.04
    for box in second.values():
        assert 0 <= box["x"] <= 1
        assert 0 <= box["y"] <= 1
        assert 0 < box["width"] <= 1
        assert 0 < box["height"] <= 1
        assert box["x"] + box["width"] <= 1
        assert box["y"] + box["height"] <= 1


def videos_for_history() -> list[dict[str, object]]:
    start = datetime(2025, 1, 1, tzinfo=UTC)
    return [
        {
            "video_id": f"v{index:02d}",
            "channel_id": "channel-a",
            "published_at": (start + timedelta(days=index)).isoformat(),
            "duration_seconds": 600,
            "view_count": 1_000 + index * 100,
        }
        for index in range(25)
    ]


def test_causal_labels_use_only_prior_uploads() -> None:
    now = datetime(2026, 7, 26, tzinfo=UTC)
    rows = build_causal_targets(videos_for_history(), now=now)
    first_graded = next(row for row in rows if row["target_y"] is not None)
    assert first_graded["video_id"] == "v20"
    assert first_graded["baseline_history_ids"] == [
        f"v{index:02d}" for index in range(20)
    ]
    assert all(
        history_id < str(first_graded["video_id"])
        for history_id in first_graded["baseline_history_ids"]
    )
    assert audit_chronological_leakage(rows) == []


def test_chronological_audit_detects_future_history() -> None:
    rows = videos_for_history()[:2]
    rows[0]["baseline_history_ids"] = ["v01"]
    rows[1]["baseline_history_ids"] = []
    issues = audit_chronological_leakage(rows)
    assert issues == [
        {
            "video_id": "v00",
            "history_id": "v01",
            "reason": "history_is_not_earlier",
        }
    ]


@pytest.mark.parametrize(
    ("ratio", "expected"),
    [
        (0.7499, "underperform"),
        (0.75, "neutral"),
        (1.0, "neutral"),
        (1.25, "neutral"),
        (1.2501, "outperform"),
    ],
)
def test_classification_thresholds(ratio: float, expected: str) -> None:
    assert performance_class_from_ratio(ratio) == expected
