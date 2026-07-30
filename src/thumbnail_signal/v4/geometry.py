"""Normalized visual-overlay geometry for v2 clients.

All coordinates use the image's own 0..1 coordinate space. The frontend can
therefore draw overlays without uploading an image to permanent storage or
knowing the extractor's 640 by 360 working resolution.
"""

from __future__ import annotations

from typing import Any

import cv2
import numpy as np

from thumbnail_signal.features import structural

SALIENCY_GRID_COLUMNS = 12
SALIENCY_GRID_ROWS = 7

# A conservative content inset. The duration badge remains a separate overlay
# because it is not safe content, even when it falls inside the outer frame.
SAFE_ZONE = {"x": 0.04, "y": 0.05, "width": 0.92, "height": 0.87}
DURATION_BADGE = {
    "x": structural.BADGE_X,
    "y": structural.BADGE_Y,
    "width": round(1.0 - structural.BADGE_X, 4),
    "height": round(1.0 - structural.BADGE_Y, 4),
}


def _round_unit(value: float) -> float:
    return round(float(min(1.0, max(0.0, value))), 4)


def _normalized_rect(
    x0: float, y0: float, x1: float, y1: float, width: int, height: int
) -> dict[str, float]:
    left = _round_unit(x0 / width)
    top = _round_unit(y0 / height)
    right = _round_unit(x1 / width)
    bottom = _round_unit(y1 / height)
    return {
        "x": left,
        "y": top,
        "width": _round_unit(right - left),
        "height": _round_unit(bottom - top),
    }


def safe_zone_geometry() -> dict[str, dict[str, float]]:
    """Return fresh dicts so callers cannot mutate module constants."""
    return {
        "content": dict(SAFE_ZONE),
        "duration_badge": dict(DURATION_BADGE),
    }


def _focal_region(saliency: np.ndarray) -> dict[str, float] | None:
    threshold = float(saliency.mean() + saliency.std())
    mask: np.ndarray = (saliency > threshold).astype(np.uint8)
    mask = cv2.morphologyEx(
        mask,
        cv2.MORPH_OPEN,
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)),
    )
    count, _labels, stats, _centroids = cv2.connectedComponentsWithStats(
        mask, connectivity=8
    )
    if count <= 1:
        return None
    index = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    x = float(stats[index, cv2.CC_STAT_LEFT])
    y = float(stats[index, cv2.CC_STAT_TOP])
    width = float(stats[index, cv2.CC_STAT_WIDTH])
    height = float(stats[index, cv2.CC_STAT_HEIGHT])
    return _normalized_rect(
        x,
        y,
        x + width,
        y + height,
        saliency.shape[1],
        saliency.shape[0],
    )


def _face_boxes(image: np.ndarray) -> tuple[list[dict[str, Any]], str | None]:
    if not structural.detectors_available():
        return [], "The frozen face or text detector artifact is unavailable."
    height, width = image.shape[:2]
    try:
        faces = structural._detect_faces(image)
    except (cv2.error, RuntimeError) as exc:
        return [], f"Face detection failed: {type(exc).__name__}."
    if faces is None:
        return [], None

    boxes = []
    for face in faces:
        x, y, box_width, box_height = (float(v) for v in face[:4])
        boxes.append(
            {
                **_normalized_rect(x, y, x + box_width, y + box_height, width, height),
                "confidence": round(float(face[14]), 4),
            }
        )
    return boxes, None


def _text_boxes(image: np.ndarray) -> tuple[list[dict[str, Any]], str | None]:
    if not structural.detectors_available():
        return [], "The frozen face or text detector artifact is unavailable."
    height, width = image.shape[:2]
    try:
        boxes, confidences = structural._detect_text(image)
    except (cv2.error, RuntimeError) as exc:
        return [], f"Text detection failed: {type(exc).__name__}."
    if boxes is None:
        return [], None

    normalized = []
    confidence_values = (
        list(confidences) if confidences is not None else [None] * len(boxes)
    )
    for quad, confidence in zip(boxes, confidence_values):
        points = np.asarray(quad, dtype=np.float64).reshape(-1, 2)
        rect = _normalized_rect(
            float(points[:, 0].min()),
            float(points[:, 1].min()),
            float(points[:, 0].max()),
            float(points[:, 1].max()),
            width,
            height,
        )
        if confidence is not None:
            rect["confidence"] = round(float(confidence), 4)
        normalized.append(rect)
    return normalized, None


def extract_overlay_geometry(image_bgr: np.ndarray) -> dict[str, Any]:
    image = structural._to_working_size(image_bgr)
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    saliency = structural.saliency_map(gray)
    compact = cv2.resize(
        saliency,
        (SALIENCY_GRID_COLUMNS, SALIENCY_GRID_ROWS),
        interpolation=cv2.INTER_AREA,
    )
    face_boxes, face_reason = _face_boxes(image)
    text_boxes, text_reason = _text_boxes(image)

    return {
        "coordinate_space": "normalized_0_1",
        "text_boxes": text_boxes,
        "face_boxes": face_boxes,
        "focal_region": _focal_region(saliency),
        "safe_zone": dict(SAFE_ZONE),
        "duration_badge": dict(DURATION_BADGE),
        "saliency_grid": {
            "columns": SALIENCY_GRID_COLUMNS,
            "rows": SALIENCY_GRID_ROWS,
            "values": [[round(float(value), 3) for value in row] for row in compact],
        },
        "availability": {
            "text_boxes": {"available": text_reason is None, "reason": text_reason},
            "face_boxes": {"available": face_reason is None, "reason": face_reason},
        },
    }
