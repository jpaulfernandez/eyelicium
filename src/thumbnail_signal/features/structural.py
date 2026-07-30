"""Relational and structural thumbnail measurements.

``extract.py`` measures the image as a whole: mean brightness, mean saturation,
global edge density. Those are aggregates, and an aggregate cannot express the
property the attention literature treats as decisive — *figure-ground
separation*, which is a relationship between a subject and what sits behind it.
Two thumbnails with identical histograms can differ completely in whether the
eye has somewhere to land.

Everything here measures a relationship or a structure rather than a level:

- **Saliency structure** — how many things compete for attention, how
  concentrated the attention mass is, and where it sits. A single dominant
  region is the well-evidenced ideal; several equal ones is the common failure.
- **Figure-ground** — how far the salient subject sits from its immediate
  surround in lightness and chroma.
- **Boundary concentration** — whether contrast is gathered at one edge or
  smeared across the frame. The distinction between *structured* and *maximised*
  contrast, which global standard deviation cannot see.
- **Legibility** — what survives being shrunk to feed size.
- **Faces and text** — real detections, replacing the skin-chroma and MSER
  proxies in ``extract.py``.

**This module is deliberately separate from ``extract.py``.** That module's
``FEATURE_NAMES`` is a contract: the trained bundle stores it and the service
asserts against it, so appending to it would invalidate the shipped model.
Nothing here is wired into the release path — it feeds diagnostics, and the
measurement-style product, which reports observations rather than predictions.

Detector weights live in ``artifacts/detectors/`` and are not bundled with
OpenCV; see ``docs/feature-ceiling-findings.md`` for provenance.
"""

from __future__ import annotations

import math
import os
import threading

import cv2
import numpy as np

WORK_WIDTH = 640
WORK_HEIGHT = 360

DETECTOR_DIR = "artifacts/detectors"
YUNET_PATH = os.path.join(DETECTOR_DIR, "face_detection_yunet_2023mar.onnx")
DBNET_PATH = os.path.join(DETECTOR_DIR, "text_detection_en_ppocrv3_2023may.onnx")

# YouTube's duration badge occupies the bottom-right corner. Anything a designer
# puts here is covered in every surface that shows the badge.
BADGE_X = 0.78
BADGE_Y = 0.82

# The smallest surface a thumbnail is asked to survive (playlists, end screens).
FEED_WIDTH = 120
FEED_HEIGHT = 68

STRUCTURAL_FEATURE_NAMES: list[str] = [
    # Saliency structure
    "sal_coverage",
    "sal_gini",
    "sal_top_blob_frac",
    "sal_blob_count",
    "sal_second_blob_ratio",
    "sal_centroid_offset",
    "sal_centroid_thirds_affinity",
    # Figure-ground separation
    "fg_delta_e76",
    "fg_delta_lightness",
    "fg_delta_chroma",
    "fg_boundary_concentration",
    # Legibility at feed size
    "legibility_ssim_120",
    "legibility_edge_retention",
    # Cognitive load / clutter
    "clutter_jpeg_density",
    "clutter_region_count",
    # Faces (real detection)
    "face_count",
    "face_max_area_frac",
    "face_center_offset",
    "face_confidence_max",
    # Text (real detection)
    "textd_box_count",
    "textd_area_frac",
    "textd_max_height_frac",
    "textd_badge_collision",
    "textd_band_concentration",
]

_face_detector: cv2.FaceDetectorYN | None = None
_text_detector: cv2.dnn.TextDetectionModel_DB | None = None
# OpenCV DNN network instances mutate internal input and graph buffers during
# forward passes. FastAPI runs measurements in a worker pool, so sharing either
# detector without a lock can corrupt those buffers when A/B requests overlap.
_face_detector_lock = threading.RLock()
_text_detector_lock = threading.RLock()


def detectors_available() -> bool:
    return os.path.exists(YUNET_PATH) and os.path.exists(DBNET_PATH)


def _get_face_detector() -> cv2.FaceDetectorYN:
    global _face_detector
    with _face_detector_lock:
        if _face_detector is None:
            _face_detector = cv2.FaceDetectorYN.create(
                YUNET_PATH, "", (WORK_WIDTH, WORK_HEIGHT), 0.6, 0.3, 5000
            )
        return _face_detector


def _get_text_detector() -> cv2.dnn.TextDetectionModel_DB:
    global _text_detector
    with _text_detector_lock:
        if _text_detector is None:
            model = cv2.dnn.TextDetectionModel_DB(DBNET_PATH)
            model.setBinaryThreshold(0.3)
            model.setPolygonThreshold(0.5)
            model.setMaxCandidates(200)
            model.setUnclipRatio(2.0)
            # Input dimensions must be multiples of 32 for the DB backbone.
            model.setInputParams(
                1 / 255.0,
                (640, 384),
                (122.67891434, 116.66876762, 104.00698793),
                True,
            )
            _text_detector = model
        return _text_detector


def _detect_faces(image: np.ndarray) -> np.ndarray | None:
    """Run YuNet as one atomic operation.

    ``setInputSize`` and ``detect`` must share the same lock. Locking detector
    creation alone still allows another request to replace the input buffer
    while OpenCV is executing the graph.
    """
    height, width = image.shape[:2]
    with _face_detector_lock:
        detector = _get_face_detector()
        detector.setInputSize((width, height))
        _unused, faces = detector.detect(image)
        return None if faces is None else np.asarray(faces).copy()


def _detect_text(
    image: np.ndarray,
) -> tuple[np.ndarray | None, np.ndarray | None]:
    """Run the shared DB text network without overlapping forward passes."""
    with _text_detector_lock:
        boxes, confidences = _get_text_detector().detect(image)
        safe_boxes = None if boxes is None else np.asarray(boxes).copy()
        safe_confidences = (
            None if confidences is None else np.asarray(confidences).copy()
        )
        return safe_boxes, safe_confidences


def _to_working_size(bgr: np.ndarray) -> np.ndarray:
    if bgr.shape[0] == WORK_HEIGHT and bgr.shape[1] == WORK_WIDTH:
        return bgr
    interpolation = cv2.INTER_AREA if bgr.shape[1] > WORK_WIDTH else cv2.INTER_LINEAR
    return cv2.resize(bgr, (WORK_WIDTH, WORK_HEIGHT), interpolation=interpolation)


# --------------------------------------------------------------------------
# Saliency
# --------------------------------------------------------------------------


def saliency_map(gray: np.ndarray) -> np.ndarray:
    """Spectral-residual saliency (Hou & Zhang, 2007), normalised to 0..1.

    ``cv2.saliency`` ships only in contrib builds, and this repository runs
    ``opencv-python-headless``. The spectral-residual method is short enough to
    implement directly: the log-amplitude spectrum minus its own local average
    isolates what is statistically unusual in the image, which is a reasonable
    stand-in for what draws the eye pre-attentively.
    """
    small = cv2.resize(gray, (64, 36), interpolation=cv2.INTER_AREA).astype(np.float64)

    spectrum = np.fft.fft2(small)
    log_amplitude = np.log(np.abs(spectrum) + 1e-8)
    phase = np.angle(spectrum)
    residual = log_amplitude - cv2.blur(log_amplitude, (3, 3))

    reconstructed = np.abs(np.fft.ifft2(np.exp(residual + 1j * phase))) ** 2
    smoothed = cv2.GaussianBlur(reconstructed, (9, 9), 2.5)
    resized = cv2.resize(
        smoothed, (gray.shape[1], gray.shape[0]), interpolation=cv2.INTER_LINEAR
    )

    spread = float(resized.max() - resized.min())
    if spread < 1e-12:
        return np.zeros_like(resized)
    return (resized - resized.min()) / spread


def _gini(values: np.ndarray) -> float:
    """Concentration of saliency mass. 0 = spread evenly, 1 = all in one place."""
    flat = np.sort(values.ravel())
    total = float(flat.sum())
    if total <= 1e-12:
        return 0.0
    n = len(flat)
    index = np.arange(1, n + 1)
    return float((2.0 * float((index * flat).sum())) / (n * total) - (n + 1) / n)


def _saliency_features(
    saliency: np.ndarray,
) -> tuple[dict[str, float], np.ndarray]:
    height, width = saliency.shape
    frame_area = float(height * width)

    # A blob has to be clearly above the frame's own average to count as
    # competing for attention.
    threshold = float(saliency.mean() + saliency.std())
    mask = (saliency > threshold).astype(np.uint8)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)

    count, _labels, stats, centroids = cv2.connectedComponentsWithStats(
        mask, connectivity=8
    )
    blobs = [
        (stats[i, cv2.CC_STAT_AREA], i)
        for i in range(1, count)
        if stats[i, cv2.CC_STAT_AREA] > frame_area * 0.002
    ]
    blobs.sort(reverse=True)

    top_frac = blobs[0][0] / frame_area if blobs else 0.0
    second_ratio = (blobs[1][0] / blobs[0][0]) if len(blobs) >= 2 else 0.0

    if blobs:
        cx, cy = centroids[blobs[0][1]]
    else:
        total = float(saliency.sum())
        if total > 1e-12:
            ys, xs = np.mgrid[0:height, 0:width]
            cx = float((xs * saliency).sum() / total)
            cy = float((ys * saliency).sum() / total)
        else:
            cx, cy = width / 2.0, height / 2.0

    nx, ny = cx / width, cy / height
    offset = math.hypot(nx - 0.5, ny - 0.5) / math.hypot(0.5, 0.5)

    # Distance to the nearest rule-of-thirds intersection, inverted so that
    # higher means better placed. Centre bias and compositional interest pull in
    # different directions; measuring both lets the data arbitrate.
    thirds = [(x, y) for x in (1 / 3, 2 / 3) for y in (1 / 3, 2 / 3)]
    nearest = min(math.hypot(nx - tx, ny - ty) for tx, ty in thirds)
    thirds_affinity = max(0.0, 1.0 - nearest / 0.5)

    features = {
        "sal_coverage": float(mask.mean()),
        "sal_gini": _gini(saliency),
        "sal_top_blob_frac": float(top_frac),
        "sal_blob_count": float(min(len(blobs), 10)) / 10.0,
        "sal_second_blob_ratio": float(second_ratio),
        "sal_centroid_offset": float(offset),
        "sal_centroid_thirds_affinity": float(thirds_affinity),
    }

    subject = np.zeros(mask.shape, dtype=np.uint8)
    if blobs:
        subject = (_labels == blobs[0][1]).astype(np.uint8)
    return features, subject


# --------------------------------------------------------------------------
# Figure-ground
# --------------------------------------------------------------------------


def _figure_ground_features(
    image: np.ndarray, lab: np.ndarray, gray: np.ndarray, subject: np.ndarray
) -> dict[str, float]:
    """Separation between the salient subject and the ring of pixels around it.

    Uses CIE76 (Euclidean distance in L*a*b*) rather than CIEDE2000. CIEDE2000's
    corrections matter for near-threshold industrial colour matching; here the
    comparison is between two region *means* that are usually far apart, where
    the extra terms change the ordering very little and add real risk of an
    implementation bug. ``fg_delta_lightness`` is reported separately because
    lightness contrast is what survives being shrunk to feed size.
    """
    empty = {
        "fg_delta_e76": 0.0,
        "fg_delta_lightness": 0.0,
        "fg_delta_chroma": 0.0,
        "fg_boundary_concentration": 0.0,
    }
    if subject.sum() < 64:
        return empty

    # The relevant background is what immediately surrounds the subject, not the
    # whole frame: a subject is read against its neighbourhood.
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25))
    dilated = cv2.dilate(subject, kernel, iterations=1)
    ring = (dilated > 0) & (subject == 0)
    if ring.sum() < 64:
        return empty

    subject_mask = subject > 0
    lab_f = lab.astype(np.float64)
    # OpenCV packs L into 0..255 and a/b into 0..255 with a 128 offset.
    L = lab_f[:, :, 0] * (100.0 / 255.0)
    a = lab_f[:, :, 1] - 128.0
    b = lab_f[:, :, 2] - 128.0

    sl, sa, sb = L[subject_mask].mean(), a[subject_mask].mean(), b[subject_mask].mean()
    rl, ra, rb = L[ring].mean(), a[ring].mean(), b[ring].mean()

    delta_e = math.sqrt((sl - rl) ** 2 + (sa - ra) ** 2 + (sb - rb) ** 2)
    delta_chroma = abs(math.hypot(sa, sb) - math.hypot(ra, rb))

    # Is contrast gathered at the subject's outline, or spread over the frame?
    gradient = cv2.magnitude(
        cv2.Sobel(gray, cv2.CV_64F, 1, 0, ksize=3),
        cv2.Sobel(gray, cv2.CV_64F, 0, 1, ksize=3),
    )
    outline = (
        cv2.morphologyEx(
            subject,
            cv2.MORPH_GRADIENT,
            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)),
        )
        > 0
    )
    total_gradient = float(gradient.sum())
    concentration = (
        float(gradient[outline].sum()) / total_gradient
        if total_gradient > 1e-9
        else 0.0
    )
    # Normalise by the outline's share of the frame so a large subject is not
    # credited merely for having a long perimeter. The resulting ratio is ~1
    # when gradient is spread evenly and rises when it gathers at the outline;
    # measured p95 is ~2.75, so 4.0 is the scaling divisor.
    outline_share = float(outline.mean())
    if outline_share > 1e-9:
        concentration = concentration / outline_share / 4.0

    return {
        # Scaled into roughly unit range to sit alongside the other blocks.
        "fg_delta_e76": float(min(delta_e, 150.0) / 150.0),
        "fg_delta_lightness": float(min(abs(sl - rl), 100.0) / 100.0),
        "fg_delta_chroma": float(min(delta_chroma, 100.0) / 100.0),
        "fg_boundary_concentration": float(min(concentration, 1.0)),
    }


# --------------------------------------------------------------------------
# Legibility and clutter
# --------------------------------------------------------------------------


def _ssim(a: np.ndarray, b: np.ndarray) -> float:
    """Mean SSIM between two single-channel images, uniform 8x8 window."""
    a = a.astype(np.float64)
    b = b.astype(np.float64)
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2

    mu_a = cv2.blur(a, (8, 8))
    mu_b = cv2.blur(b, (8, 8))
    sigma_a = cv2.blur(a * a, (8, 8)) - mu_a * mu_a
    sigma_b = cv2.blur(b * b, (8, 8)) - mu_b * mu_b
    sigma_ab = cv2.blur(a * b, (8, 8)) - mu_a * mu_b

    numerator = (2 * mu_a * mu_b + c1) * (2 * sigma_ab + c2)
    denominator = (mu_a**2 + mu_b**2 + c1) * (sigma_a + sigma_b + c2)
    return float(np.mean(numerator / (denominator + 1e-12)))


def _legibility_features(image: np.ndarray, gray: np.ndarray) -> dict[str, float]:
    """What survives the shrink to feed size — the squint test, as a number."""
    shrunk = cv2.resize(gray, (FEED_WIDTH, FEED_HEIGHT), interpolation=cv2.INTER_AREA)
    restored = cv2.resize(
        shrunk, (gray.shape[1], gray.shape[0]), interpolation=cv2.INTER_LINEAR
    )

    full_edges = float((cv2.Canny(gray, 80, 200) > 0).mean())
    small_edges = float((cv2.Canny(shrunk, 80, 200) > 0).mean())

    # Shrinking merges fine detail into fewer, stronger edges, so edge *density*
    # normally rises: the measured median ratio is 2.39 and p95 is 3.82. Capping
    # at 2.0 would flatten 71% of the corpus onto the ceiling, so the scale runs
    # to 5.0. Low values mean detail that did not survive the shrink.
    return {
        "legibility_ssim_120": _ssim(gray, restored),
        "legibility_edge_retention": float(
            min(small_edges / full_edges, 5.0) / 5.0 if full_edges > 1e-9 else 0.0
        ),
    }


def _clutter_features(image: np.ndarray, gray: np.ndarray) -> dict[str, float]:
    """Visual complexity, as compressibility and as region count."""
    ok, buffer = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), 75])
    density = (len(buffer) / float(image.shape[0] * image.shape[1])) if ok else 0.0

    # Quantise heavily, then count regions that survive: a busy frame keeps many.
    quantised = (gray // 32).astype(np.uint8)
    regions = 0
    for level in range(8):
        mask = (quantised == level).astype(np.uint8)
        if mask.sum() < gray.size * 0.01:
            continue
        count, _, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
        regions += sum(
            1 for i in range(1, count) if stats[i, cv2.CC_STAT_AREA] > gray.size * 0.005
        )

    return {
        "clutter_jpeg_density": float(min(density, 1.0)),
        "clutter_region_count": float(min(regions, 40)) / 40.0,
    }


# --------------------------------------------------------------------------
# Faces and text
# --------------------------------------------------------------------------


def _face_features(image: np.ndarray) -> dict[str, float]:
    height, width = image.shape[:2]
    frame_area = float(height * width)

    faces = _detect_faces(image)

    if faces is None or len(faces) == 0:
        return {
            "face_count": 0.0,
            "face_max_area_frac": 0.0,
            "face_center_offset": 0.0,
            "face_confidence_max": 0.0,
        }

    areas = [float(f[2] * f[3]) for f in faces]
    largest = int(np.argmax(areas))
    fx, fy, fw, fh = faces[largest][:4]
    cx, cy = (fx + fw / 2.0) / width, (fy + fh / 2.0) / height

    return {
        "face_count": float(min(len(faces), 8)) / 8.0,
        "face_max_area_frac": float(min(areas[largest] / frame_area, 1.0)),
        "face_center_offset": float(
            math.hypot(cx - 0.5, cy - 0.5) / math.hypot(0.5, 0.5)
        ),
        "face_confidence_max": float(max(float(f[14]) for f in faces)),
    }


def _text_features(image: np.ndarray) -> dict[str, float]:
    """Real text-region geometry, replacing the MSER glyph proxy.

    ``textd_max_height_frac`` is the one that matters most for the mobile
    legibility question: a 1280x720 thumbnail shown at 120px wide scales by
    0.094, so text under roughly 9% of frame height renders below ~6px and is
    not read at feed size.
    """
    height, width = image.shape[:2]
    frame_area = float(height * width)

    boxes, _confidences = _detect_text(image)
    if boxes is None or len(boxes) == 0:
        return {
            "textd_box_count": 0.0,
            "textd_area_frac": 0.0,
            "textd_max_height_frac": 0.0,
            "textd_badge_collision": 0.0,
            "textd_band_concentration": 0.0,
        }

    total_area = 0.0
    max_height = 0.0
    badge_area = 0.0
    centers: list[float] = []

    badge_x0, badge_y0 = BADGE_X * width, BADGE_Y * height

    for quad in boxes:
        points = np.asarray(quad, dtype=np.float64).reshape(-1, 2)
        x0, y0 = points[:, 0].min(), points[:, 1].min()
        x1, y1 = points[:, 0].max(), points[:, 1].max()
        w, h = max(0.0, x1 - x0), max(0.0, y1 - y0)
        if w <= 0 or h <= 0:
            continue

        total_area += w * h
        max_height = max(max_height, h / height)
        centers.append((y0 + y1) / 2.0 / height)

        overlap_w = max(0.0, min(x1, float(width)) - max(x0, badge_x0))
        overlap_h = max(0.0, min(y1, float(height)) - max(y0, badge_y0))
        badge_area += overlap_w * overlap_h

    if not centers:
        return {
            "textd_box_count": 0.0,
            "textd_area_frac": 0.0,
            "textd_max_height_frac": 0.0,
            "textd_badge_collision": 0.0,
            "textd_band_concentration": 0.0,
        }

    band = float(max(0.0, 1.0 - 2.0 * np.std(centers))) if len(centers) >= 2 else 1.0

    return {
        "textd_box_count": float(min(len(centers), 12)) / 12.0,
        "textd_area_frac": float(min(total_area / frame_area, 1.0)),
        "textd_max_height_frac": float(min(max_height, 1.0)),
        "textd_badge_collision": float(min(badge_area / (total_area + 1e-9), 1.0)),
        "textd_band_concentration": band,
    }


# --------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------


def extract_structural_features(image_bgr: np.ndarray) -> dict[str, float]:
    """Every structural measurement for one thumbnail."""
    image = _to_working_size(image_bgr)
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)

    saliency = saliency_map(gray)
    features, subject = _saliency_features(saliency)
    features.update(_figure_ground_features(image, lab, gray, subject))
    features.update(_legibility_features(image, gray))
    features.update(_clutter_features(image, gray))
    features.update(_face_features(image))
    features.update(_text_features(image))
    return features


def structural_vector(features: dict[str, float]) -> np.ndarray:
    return np.array(
        [float(features[name]) for name in STRUCTURAL_FEATURE_NAMES], dtype=np.float64
    )
