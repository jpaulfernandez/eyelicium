"""Inference for the position-controlled human first-look model."""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

from thumbnail_signal.features import extract_image_features
from thumbnail_signal.v4.config import project_root

ARTIFACT_SCHEMA = "thumbnail-signal-attention-choice-v1"
DEFAULT_ARTIFACT = (
    project_root() / "artifacts" / "attention" / "first-look-general-v1.json"
)

_CATEGORY_MAP = {
    "tech": "technology",
    "gaming": "gaming",
    "education": "education",
    "vlog": "lifestyle",
    "entertainment": "entertainment",
    "news_politics": "news_politics",
    "beauty_fashion": "lifestyle",
    "food_cooking": "food_cooking",
    "fitness_health": "fitness_health",
    "travel_lifestyle": "lifestyle",
    "music_podcasts": "music_podcasts",
    "finance_business": "finance_business",
    "general": "general",
}

_FEATURE_COPY: dict[str, tuple[str, str]] = {
    "brightness_mean": (
        "overall brightness",
        "Adjust the overall brightness while keeping the main subject easy to find.",
    ),
    "brightness_std": (
        "light-and-dark contrast",
        "Try a clearer light-and-dark difference around the main subject.",
    ),
    "contrast_rms": (
        "tonal contrast",
        "Try separating the subject from its background with a clearer tonal contrast.",
    ),
    "saturation_mean": (
        "colour intensity",
        "Test a small change in colour intensity, then check it again at phone size.",
    ),
    "saturation_std": (
        "colour contrast",
        "Test a more deliberate contrast between muted and vivid areas.",
    ),
    "vivid_pixel_frac": (
        "amount of vivid colour",
        "Change the amount of vivid colour around the focal subject, not everywhere.",
    ),
    "colorfulness": (
        "colour variety",
        "Try a tighter colour palette or one stronger accent colour.",
    ),
    "hue_entropy": (
        "colour variety",
        "Try simplifying the palette so the first focal point is easier to identify.",
    ),
    "dominant_color_frac": (
        "dominant colour",
        "Try giving one colour a clearer supporting role around the focal subject.",
    ),
    "edge_density": (
        "visual detail",
        "Remove one non-essential detail and check whether the focal subject reads faster.",
    ),
    "detail_energy": (
        "fine detail",
        "Simplify fine detail around the focal subject and retest at feed size.",
    ),
    "center_border_contrast": (
        "centre-to-edge separation",
        "Try separating the focal area more clearly from the outer edges.",
    ),
    "luma_third_spread": (
        "brightness balance",
        "Test a more deliberate brightness difference between the main area and the rest.",
    ),
    "text_area_frac": (
        "text footprint",
        "Try one version with a smaller, clearer text block and compare it at phone size.",
    ),
    "text_region_count": (
        "number of text areas",
        "Consolidate competing text areas into one clearer message.",
    ),
    "text_band_concentration": (
        "text grouping",
        "Group the text more deliberately so it does not compete with the focal subject.",
    ),
    "skin_area_frac": (
        "visible person area",
        "Test a crop that changes how prominently the person appears.",
    ),
    "largest_skin_blob_frac": (
        "largest visible person",
        "Test a tighter or looser person crop and compare the first-look result.",
    ),
    "skin_blob_count": (
        "number of visible people",
        "Check whether every visible person is needed for the idea to read quickly.",
    ),
}

_FEATURE_MEANING: dict[str, str] = {
    "brightness_mean": "Overall brightness is how light or dark the whole image looks.",
    "brightness_std": (
        "Light-and-dark contrast is the difference between the brighter and "
        "darker parts of the image."
    ),
    "contrast_rms": (
        "Tonal contrast is how strongly light and dark areas separate from "
        "each other."
    ),
    "saturation_mean": (
        "Colour intensity is how vivid or muted the colours look overall."
    ),
    "saturation_std": (
        "Colour contrast is the difference between vivid and muted areas."
    ),
    "vivid_pixel_frac": (
        "Amount of vivid colour is how much of the image uses strongly "
        "saturated colour."
    ),
    "colorfulness": (
        "Colour variety is how many colour families appear across the image. "
        "A tight palette has less variety; many competing hues have more."
    ),
    "hue_entropy": (
        "Colour variety is how many colour families appear across the image. "
        "A tight palette has less variety; many competing hues have more."
    ),
    "dominant_color_frac": (
        "Dominant colour is how much of the image is carried by one main colour."
    ),
    "edge_density": (
        "Visual detail is the amount of small edges and texture competing in the image."
    ),
    "detail_energy": (
        "Fine detail is the amount of small texture that may disappear at feed size."
    ),
    "center_border_contrast": (
        "Centre-to-edge separation is how clearly the middle of the image stands "
        "apart from its edges."
    ),
    "luma_third_spread": (
        "Brightness balance is how light and dark areas are distributed across "
        "the frame."
    ),
    "text_area_frac": (
        "Text footprint is how much of the thumbnail is occupied by text."
    ),
    "text_region_count": (
        "Number of text areas counts the separate groups of text competing for attention."
    ),
    "text_band_concentration": (
        "Text grouping is how tightly the words are collected into one readable area."
    ),
    "skin_area_frac": (
        "Visible person area is how much of the frame appears to contain a person."
    ),
    "largest_skin_blob_frac": (
        "Largest visible person is how prominently the main person fills the frame."
    ),
    "skin_blob_count": (
        "Number of visible people estimates how many separate people appear in the frame."
    ),
}


class AttentionArtifactError(RuntimeError):
    """Raised when the research-preview artifact is absent or malformed."""


def _artifact_path() -> Path:
    override = os.environ.get("ATTENTION_MODEL_PATH")
    return Path(override).expanduser() if override else DEFAULT_ARTIFACT


@lru_cache(maxsize=1)
def _artifact() -> dict[str, Any]:
    path = _artifact_path()
    if not path.is_file():
        raise AttentionArtifactError(
            "The first-look attention artifact has not been trained yet."
        )
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise AttentionArtifactError(
            "The first-look attention artifact could not be read."
        ) from exc
    if payload.get("schema_version") != ARTIFACT_SCHEMA:
        raise AttentionArtifactError(
            "The first-look attention artifact uses an unsupported schema."
        )
    feature_names = payload.get("feature_names")
    reference_features = np.asarray(payload.get("reference_features"), dtype=float)
    if (
        not isinstance(feature_names, list)
        or reference_features.ndim != 2
        or reference_features.shape[1] != len(feature_names)
    ):
        raise AttentionArtifactError(
            "The first-look attention artifact has inconsistent features."
        )
    for device in ("mobile", "desktop"):
        model = payload.get("models", {}).get(device, {})
        if len(model.get("image_coefficients", [])) != len(feature_names):
            raise AttentionArtifactError(
                f"The {device} first-look model has inconsistent coefficients."
            )
    return payload


def _midrank_percentile(value: float, reference: np.ndarray) -> float:
    if not len(reference):
        return 50.0
    below = float(np.sum(reference < value))
    equal = float(np.sum(np.isclose(reference, value, rtol=1e-9, atol=1e-12)))
    return 100.0 * (below + 0.5 * equal) / len(reference)


def _study_category(category: str) -> str:
    return _CATEGORY_MAP.get(category.strip().lower(), "general")


def _reference_rows(
    payload: dict[str, Any],
    category: str,
) -> tuple[np.ndarray, str]:
    matrix = np.asarray(payload["reference_features"], dtype=float)
    categories = np.asarray(payload["reference_categories"], dtype=str)
    mapped = _study_category(category)
    if mapped == "general":
        return matrix, "all study categories"
    mask = categories == mapped
    if not np.any(mask):
        return matrix, "all study categories"
    return matrix[mask], mapped.replace("_", " ")


def _vector(image_bgr: np.ndarray, payload: dict[str, Any]) -> tuple[np.ndarray, dict[str, float]]:
    measured = extract_image_features(image_bgr)
    names = list(payload["feature_names"])
    missing = [name for name in names if name not in measured]
    if missing:
        raise AttentionArtifactError(
            f"The live extractor is missing attention features: {', '.join(missing)}"
        )
    raw = np.asarray([measured[name] for name in names], dtype=float)
    mean = np.asarray(payload["feature_mean"], dtype=float)
    scale = np.asarray(payload["feature_scale"], dtype=float)
    return (raw - mean) / scale, measured


def _driver_rows(
    *,
    payload: dict[str, Any],
    vector: np.ndarray,
    reference: np.ndarray,
    coefficients: np.ndarray,
    limit: int = 2,
) -> tuple[list[dict[str, Any]], str]:
    baseline = reference.mean(axis=0)
    contributions = coefficients * (vector - baseline)
    order = np.argsort(np.abs(contributions))[::-1]
    rows: list[dict[str, Any]] = []
    used_labels: set[str] = set()
    weakest_index: int | None = None
    for index in order:
        effect = float(contributions[index])
        if not np.isfinite(effect) or abs(effect) < 0.01:
            continue
        feature = str(payload["feature_names"][index])
        label, _recommendation = _FEATURE_COPY.get(
            feature,
            (feature.replace("_", " "), "Test one visual change at a time."),
        )
        if effect < 0 and weakest_index is None:
            weakest_index = int(index)
        # Two raw colour measurements can resolve to the same creator-facing
        # label (for example colorfulness and hue entropy). Repeating the label
        # makes one model explanation look like two independent findings.
        if label in used_labels:
            continue
        used_labels.add(label)
        movement = "raised" if effect > 0 else "lowered"
        meaning = _FEATURE_MEANING.get(
            feature,
            f"{label.capitalize()} is one visual characteristic measured in the image.",
        )
        rows.append(
            {
                "feature": feature,
                "label": label,
                "effect": round(effect, 4),
                "direction": "supports" if effect > 0 else "limits",
                "sentence": (
                    f"{meaning} Its current level {movement} this score when "
                    "compared with the study thumbnails."
                ),
            }
        )
        if len(rows) >= limit:
            break

    if weakest_index is None:
        recommendation = (
            "Protect the current focal structure and test only one visual change "
            "at a time."
        )
    else:
        feature = str(payload["feature_names"][weakest_index])
        recommendation = _FEATURE_COPY.get(
            feature,
            (feature.replace("_", " "), "Test one visual change at a time."),
        )[1]
    return rows, recommendation


def _device_score(
    *,
    payload: dict[str, Any],
    device: str,
    vector: np.ndarray,
    reference: np.ndarray,
    reference_label: str,
) -> dict[str, Any]:
    model = payload["models"][device]
    coefficients = np.asarray(model["image_coefficients"], dtype=float)
    utility = float(vector @ coefficients)
    reference_utility = reference @ coefficients
    score = _midrank_percentile(utility, reference_utility)

    bootstrap = np.asarray(model.get("bootstrap_image_coefficients", []), dtype=float)
    bootstrap_scores: list[float] = []
    if bootstrap.ndim == 2 and bootstrap.shape[1] == len(vector):
        for row in bootstrap:
            bootstrap_scores.append(
                _midrank_percentile(float(vector @ row), reference @ row)
            )
    if bootstrap_scores:
        low, high = np.quantile(bootstrap_scores, [0.10, 0.90])
    else:
        low, high = max(0.0, score - 20.0), min(100.0, score + 20.0)

    if score >= 67:
        band = "stronger_signal"
        summary = (
            "This image contains more of the visual patterns selected early "
            "in this part of the study."
        )
    elif score <= 33:
        band = "weaker_signal"
        summary = (
            "This image contains less of the visual patterns selected early "
            "in this part of the study."
        )
    else:
        band = "middle"
        summary = (
            "This image sits near the middle of the visual patterns measured "
            "in this part of the study."
        )

    drivers, recommendation = _driver_rows(
        payload=payload,
        vector=vector,
        reference=reference,
        coefficients=coefficients,
    )
    rounded_score = round(float(np.clip(score, 0.0, 100.0)), 1)
    return {
        "device": device,
        "score": rounded_score,
        "interval": [
            round(float(np.clip(low, 0.0, 100.0)), 1),
            round(float(np.clip(high, 0.0, 100.0)), 1),
        ],
        "band": band,
        "confidence": str(model["confidence"]),
        "summary": summary,
        "rank_statement": (
            f"It sits above about {round(rounded_score):d} in 100 "
            f"{reference_label} thumbnails on this early {device} signal."
        ),
        "drivers": drivers,
        "recommendation": recommendation,
        "completed_sessions": int(model["completed_sessions"]),
        "choice_trials": int(model["choice_trials"]),
        "validation": dict(model["validation"]),
    }


def model_status() -> dict[str, Any]:
    try:
        payload = _artifact()
    except AttentionArtifactError as exc:
        return {
            "available": False,
            "status": "unavailable",
            "reason": str(exc),
        }
    return {
        "available": True,
        "status": str(payload["status"]),
        "model_version": str(payload["model_version"]),
        "study_version": str(payload["study"]["study_version"]),
        "completed_sessions": int(payload["study"]["completed_sessions"]),
        "choice_trials": int(payload["study"]["choice_trials"]),
        "position_controlled": True,
        "performance_labels_used": False,
    }


def score_candidate(image_bgr: np.ndarray, category: str = "general") -> dict[str, Any]:
    payload = _artifact()
    vector, _measured = _vector(image_bgr, payload)
    reference, reference_label = _reference_rows(payload, category)
    return {
        "available": True,
        "status": str(payload["status"]),
        "model_version": str(payload["model_version"]),
        "study": dict(payload["study"]),
        "reference": {
            "category": _study_category(category),
            "label": reference_label,
            "thumbnails": len(reference),
        },
        "mobile": _device_score(
            payload=payload,
            device="mobile",
            vector=vector,
            reference=reference,
            reference_label=reference_label,
        ),
        "desktop": _device_score(
            payload=payload,
            device="desktop",
            vector=vector,
            reference=reference,
            reference_label=reference_label,
        ),
        "limitation": str(payload["limitation"]),
        "title_used": False,
        "position_controlled_during_training": True,
        "quality_score_affected": False,
        "performance_labels_used": False,
    }


def _pair_device(
    *,
    payload: dict[str, Any],
    device: str,
    vector_a: np.ndarray,
    vector_b: np.ndarray,
    reference: np.ndarray,
    reference_label: str,
) -> dict[str, Any]:
    score_a = _device_score(
        payload=payload,
        device=device,
        vector=vector_a,
        reference=reference,
        reference_label=reference_label,
    )
    score_b = _device_score(
        payload=payload,
        device=device,
        vector=vector_b,
        reference=reference,
        reference_label=reference_label,
    )
    model = payload["models"][device]
    coefficients = np.asarray(model["image_coefficients"], dtype=float)
    bootstrap = np.asarray(model.get("bootstrap_image_coefficients", []), dtype=float)
    delta = vector_a - vector_b
    point = float(delta @ coefficients)
    identical = bool(np.allclose(delta, 0.0, rtol=1e-9, atol=1e-12))
    if identical:
        preference = 0.5
    elif bootstrap.ndim == 2 and bootstrap.shape[1] == len(delta):
        preference = float(np.mean((bootstrap @ delta) > 0.0))
    else:
        preference = 0.5
    score_gap = float(score_a["score"] - score_b["score"])
    if abs(score_gap) < 8.0 or 0.25 < preference < 0.75:
        verdict = "too_close"
        headline = "No stable first-look lean between A and B"
    elif point > 0:
        verdict = "a"
        headline = f"The early {device} model leans toward A"
    else:
        verdict = "b"
        headline = f"The early {device} model leans toward B"

    contributions = coefficients * delta
    order = np.argsort(np.abs(contributions))[::-1]
    reasons: list[str] = []
    for index in (() if identical else order[:2]):
        feature = str(payload["feature_names"][index])
        label = _FEATURE_COPY.get(feature, (feature.replace("_", " "), ""))[0]
        side = "A" if contributions[index] > 0 else "B"
        reasons.append(
            f"{side}'s {label} pulled the learned first-look signal toward {side}."
        )

    return {
        "device": device,
        "verdict": verdict,
        "headline": headline,
        "score_a": score_a["score"],
        "score_b": score_b["score"],
        "score_gap": round(abs(score_gap), 1),
        "bootstrap_lean_to_a": round(preference, 3),
        "confidence": str(model["confidence"]),
        "reasons": reasons,
        "recommendation": (
            "Treat this as no stable attention difference; choose using clarity and "
            "fit, or collect more human first-look choices."
            if verdict == "too_close"
            else "Use this as an early model lean, then confirm it with a fresh human test."
        ),
    }


def compare_candidates(
    image_a_bgr: np.ndarray,
    image_b_bgr: np.ndarray,
    category: str = "general",
) -> dict[str, Any]:
    payload = _artifact()
    vector_a, _ = _vector(image_a_bgr, payload)
    vector_b, _ = _vector(image_b_bgr, payload)
    reference, reference_label = _reference_rows(payload, category)
    return {
        "available": True,
        "status": str(payload["status"]),
        "model_version": str(payload["model_version"]),
        "mobile": _pair_device(
            payload=payload,
            device="mobile",
            vector_a=vector_a,
            vector_b=vector_b,
            reference=reference,
            reference_label=reference_label,
        ),
        "desktop": _pair_device(
            payload=payload,
            device="desktop",
            vector_a=vector_a,
            vector_b=vector_b,
            reference=reference,
            reference_label=reference_label,
        ),
        "limitation": str(payload["limitation"]),
        "title_used": False,
        "position_controlled_during_training": True,
        "quality_score_affected": False,
        "performance_labels_used": False,
    }
