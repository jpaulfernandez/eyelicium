"""Visual and textual feature extraction for thumbnail scoring.

Every feature here is computed from data the API actually receives — the
uploaded image bytes and the candidate title — and nothing else. Channel- or
video-level metadata (category, duration, subscriber count) is deliberately
excluded: labels are assigned by within-channel median split, so any feature
that is constant within a channel carries no signal the model can use, and
including it would only invite leakage across the channel-grouped CV folds.

Features are classical CV measurements rather than a pretrained embedding
because the labelled corpus is ~800 videos; a 512-dimensional CLIP vector over
that sample size fits noise, and these measurements stay individually
interpretable enough to drive the API's ``observations`` field.
"""

from __future__ import annotations

import io
import math
import re
import unicodedata
from typing import Dict, List

import cv2
import numpy as np
from PIL import Image

# Canonical ordering. The trained bundle stores this list and the service
# asserts against it, so a reordering or rename cannot silently mismatch the
# fitted coefficients.
FEATURE_NAMES: List[str] = [
    # Exposure and tone
    "brightness_mean",
    "brightness_std",
    "dark_pixel_frac",
    "bright_pixel_frac",
    "contrast_rms",
    # Colour
    "saturation_mean",
    "saturation_std",
    "vivid_pixel_frac",
    "colorfulness",
    "warm_hue_frac",
    "red_frac",
    "hue_entropy",
    "dominant_color_frac",
    # Structure and detail
    "edge_density",
    "detail_energy",
    "center_border_contrast",
    "luma_third_spread",
    # Overlaid text
    "text_area_frac",
    "text_region_count",
    "text_band_concentration",
    # Faces / skin
    "skin_area_frac",
    "largest_skin_blob_frac",
    "skin_blob_count",
    # Title
    "title_length",
    "title_word_count",
    "title_caps_ratio",
    "title_allcaps_words",
    "title_avg_word_length",
    "title_digit_count",
    "title_has_question",
    "title_has_exclamation",
    "title_has_bracket",
    "title_symbol_frac",
    "title_emoji_count",
]

# Working resolution. Downscaling makes edge/MSER statistics comparable across
# a 1280x720 scrape and whatever a user uploads.
WORK_WIDTH = 640
WORK_HEIGHT = 360

_WORD_RE = re.compile(r"[^\W\d_]+", re.UNICODE)


def decode_image(data: bytes) -> np.ndarray:
    """Decode arbitrary uploaded bytes to a BGR array at working resolution.

    Uses PIL rather than ``cv2.imdecode`` so that EXIF orientation, palette
    images, and RGBA screenshots all normalise the same way.
    """
    with Image.open(io.BytesIO(data)) as image:
        image = image.convert("RGB")
        rgb = np.asarray(image)

    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    return _to_working_size(bgr)


def _to_working_size(bgr: np.ndarray) -> np.ndarray:
    if bgr.shape[0] == WORK_HEIGHT and bgr.shape[1] == WORK_WIDTH:
        return bgr
    interpolation = (
        cv2.INTER_AREA if bgr.shape[1] > WORK_WIDTH else cv2.INTER_LINEAR
    )
    return cv2.resize(bgr, (WORK_WIDTH, WORK_HEIGHT), interpolation=interpolation)


def extract_features(image_bgr: np.ndarray, title: str) -> Dict[str, float]:
    """Full feature dict for one (thumbnail, title) candidate."""
    features = extract_image_features(image_bgr)
    features.update(extract_title_features(title))
    return features


def feature_vector(features: Dict[str, float]) -> np.ndarray:
    """Project a feature dict onto ``FEATURE_NAMES`` order as a float array."""
    return np.array([float(features[name]) for name in FEATURE_NAMES], dtype=np.float64)


# --------------------------------------------------------------------------
# Image features
# --------------------------------------------------------------------------


def extract_image_features(image_bgr: np.ndarray) -> Dict[str, float]:
    image = _to_working_size(image_bgr)
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)

    hue = hsv[:, :, 0].astype(np.float64) * 2.0  # OpenCV packs hue into 0..179
    saturation = hsv[:, :, 1].astype(np.float64) / 255.0
    value = hsv[:, :, 2].astype(np.float64) / 255.0
    luma = lab[:, :, 0].astype(np.float64) / 255.0

    features: Dict[str, float] = {}
    features.update(_tone_features(value, luma))
    features.update(_colour_features(image, hue, saturation))
    features.update(_structure_features(gray, luma))
    features.update(_text_features(gray))
    features.update(_skin_features(image))
    return features


def _tone_features(value: np.ndarray, luma: np.ndarray) -> Dict[str, float]:
    return {
        "brightness_mean": float(value.mean()),
        "brightness_std": float(value.std()),
        "dark_pixel_frac": float((value < 0.12).mean()),
        "bright_pixel_frac": float((value > 0.92).mean()),
        "contrast_rms": float(luma.std()),
    }


def _colour_features(
    image: np.ndarray, hue: np.ndarray, saturation: np.ndarray
) -> Dict[str, float]:
    blue, green, red = (channel.astype(np.float64) for channel in cv2.split(image))

    # Hasler & Süsstrunk (2003) colourfulness metric.
    rg = red - green
    yb = 0.5 * (red + green) - blue
    colorfulness = math.sqrt(rg.std() ** 2 + yb.std() ** 2) + 0.3 * math.sqrt(
        rg.mean() ** 2 + yb.mean() ** 2
    )

    # Only hues of reasonably saturated pixels are meaningful; grey pixels carry
    # an arbitrary hue that would otherwise swamp the histogram.
    saturated = saturation > 0.20
    if saturated.sum() >= 64:
        saturated_hue = hue[saturated]
        histogram, _ = np.histogram(saturated_hue, bins=18, range=(0.0, 360.0))
        distribution = histogram / histogram.sum()
        nonzero = distribution[distribution > 0]
        hue_entropy = float(-(nonzero * np.log2(nonzero)).sum() / math.log2(18))
        dominant = float(distribution.max())
        warm = float(((saturated_hue < 60.0) | (saturated_hue > 330.0)).mean())
        red_frac = float(((saturated_hue < 20.0) | (saturated_hue > 345.0)).mean())
    else:
        hue_entropy, dominant, warm, red_frac = 0.0, 1.0, 0.0, 0.0

    return {
        "saturation_mean": float(saturation.mean()),
        "saturation_std": float(saturation.std()),
        "vivid_pixel_frac": float((saturation > 0.60).mean()),
        "colorfulness": float(colorfulness / 255.0),
        "warm_hue_frac": warm,
        "red_frac": red_frac,
        "hue_entropy": hue_entropy,
        "dominant_color_frac": dominant,
    }


def _structure_features(gray: np.ndarray, luma: np.ndarray) -> Dict[str, float]:
    edges = cv2.Canny(gray, 80, 200)
    laplacian_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())

    height, width = luma.shape
    center = luma[height // 3 : 2 * height // 3, width // 3 : 2 * width // 3]
    border_mask = np.ones_like(luma, dtype=bool)
    border_mask[height // 3 : 2 * height // 3, width // 3 : 2 * width // 3] = False
    center_border = abs(float(center.mean()) - float(luma[border_mask].mean()))

    thirds = [luma[:, i * width // 3 : (i + 1) * width // 3].mean() for i in range(3)]

    return {
        "edge_density": float((edges > 0).mean()),
        # Laplacian variance spans several orders of magnitude; compress it so
        # the linear model is not dominated by a handful of very sharp images.
        "detail_energy": float(math.log1p(laplacian_var) / 10.0),
        "center_border_contrast": center_border,
        "luma_third_spread": float(np.std(thirds)),
    }


def _text_features(gray: np.ndarray) -> Dict[str, float]:
    """Approximate overlaid-text coverage with MSER glyph candidates.

    MSER finds stable bright/dark blobs; filtering them by the size and aspect
    ratio typical of rendered characters gives a usable proxy for how much of
    the frame is occupied by burned-in text, without a text-detection model.
    """
    height, width = gray.shape
    frame_area = float(height * width)

    mser = cv2.MSER.create()
    mser.setMinArea(60)
    mser.setMaxArea(int(frame_area * 0.05))
    mser.setDelta(6)

    try:
        regions, _ = mser.detectRegions(gray)
    except cv2.error:
        regions = []

    glyph_area = 0.0
    glyph_count = 0
    row_centers: List[float] = []

    for region in regions:
        x, y, w, h = cv2.boundingRect(region.reshape(-1, 1, 2))
        if h == 0 or w == 0:
            continue
        aspect = w / float(h)
        if not (0.15 <= aspect <= 4.0):
            continue
        if not (8 <= h <= height * 0.5):
            continue
        # Glyphs fill a decent share of their own bounding box; sprawling
        # texture regions do not.
        if len(region) / float(w * h) < 0.25:
            continue
        glyph_area += w * h
        glyph_count += 1
        row_centers.append((y + h / 2.0) / height)

    # Real captions cluster into one or two horizontal bands; incidental
    # detections scatter vertically. Low spread => text-like layout.
    if len(row_centers) >= 4:
        band_concentration = float(max(0.0, 1.0 - 2.0 * np.std(row_centers)))
    else:
        band_concentration = 0.0

    return {
        "text_area_frac": float(min(1.0, glyph_area / frame_area)),
        "text_region_count": float(math.log1p(glyph_count) / 5.0),
        "text_band_concentration": band_concentration,
    }


def _skin_features(image: np.ndarray) -> Dict[str, float]:
    """Skin-tone region statistics as a face-presence proxy.

    Named for what it measures. This is chromatic segmentation in YCrCb, not
    face detection — it responds to any exposed skin and to some wood/sand
    tones — so it is reported as ``skin`` rather than ``faces`` throughout.
    """
    ycrcb = cv2.cvtColor(image, cv2.COLOR_BGR2YCrCb)
    _, cr, cb = cv2.split(ycrcb)

    mask = ((cr >= 133) & (cr <= 173) & (cb >= 77) & (cb <= 127)).astype(np.uint8)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)

    frame_area = float(image.shape[0] * image.shape[1])
    count, _, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)

    blob_areas = [
        stats[i, cv2.CC_STAT_AREA]
        for i in range(1, count)
        # Ignore speckle; a face occupies well over 0.2% of a thumbnail.
        if stats[i, cv2.CC_STAT_AREA] > frame_area * 0.002
    ]

    return {
        "skin_area_frac": float(mask.sum() / frame_area),
        "largest_skin_blob_frac": float(max(blob_areas) / frame_area) if blob_areas else 0.0,
        "skin_blob_count": float(min(len(blob_areas), 10)) / 10.0,
    }


# --------------------------------------------------------------------------
# Title features
# --------------------------------------------------------------------------


def extract_title_features(title: str) -> Dict[str, float]:
    text = (title or "").strip()
    words = _WORD_RE.findall(text)
    letters = [char for char in text if char.isalpha()]
    uppercase = [char for char in letters if char.isupper()]

    allcaps_words = sum(
        1 for word in words if len(word) >= 3 and word.isupper()
    )
    symbols = sum(
        1
        for char in text
        if not char.isalnum() and not char.isspace() and unicodedata.category(char)[0] == "P"
    )
    emoji = sum(1 for char in text if unicodedata.category(char) == "So")

    return {
        # Scaled into roughly unit range so the regulariser treats the title
        # block comparably to the image block.
        "title_length": float(min(len(text), 120)) / 120.0,
        "title_word_count": float(min(len(words), 25)) / 25.0,
        "title_caps_ratio": float(len(uppercase) / len(letters)) if letters else 0.0,
        "title_allcaps_words": float(min(allcaps_words, 6)) / 6.0,
        "title_avg_word_length": (
            float(min(sum(len(w) for w in words) / len(words), 12)) / 12.0 if words else 0.0
        ),
        "title_digit_count": float(min(sum(c.isdigit() for c in text), 8)) / 8.0,
        "title_has_question": 1.0 if "?" in text else 0.0,
        "title_has_exclamation": 1.0 if "!" in text else 0.0,
        "title_has_bracket": 1.0 if any(c in text for c in "[](){}|") else 0.0,
        "title_symbol_frac": float(symbols / len(text)) if text else 0.0,
        "title_emoji_count": float(min(emoji, 5)) / 5.0,
    }
