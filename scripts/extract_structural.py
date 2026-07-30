"""Extract structural features for every row of the sealed run, once.

    uv run python scripts/extract_structural.py

Roughly 45 minutes over 42,488 thumbnails, dominated by the two ONNX detectors.
The result is cached and keyed on the sealed ``trained_at``, following the same
convention as ``diagnose_audience_effect.py``: a cache built for a previous run
would otherwise load cleanly and silently describe the wrong dataset.

Rows are written in the sealed alignment, so ``S[i]`` corresponds to the same
video as ``X[i]`` in ``feature-cache.npz``.

Diagnostic only. Writes to ``artifacts/diagnostics/`` and nowhere else.
"""

import os
import sys
import time

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from _diagnostic_data import load_sealed_rows

from thumbnail_signal.features.structural import (
    STRUCTURAL_FEATURE_NAMES,
    detectors_available,
    extract_structural_features,
    structural_vector,
)

THUMBNAIL_DIR = "artifacts/thumbnails"
OUTPUT_DIR = "artifacts/diagnostics"
CACHE_PATH = os.path.join(OUTPUT_DIR, "structural-cache.npz")


def main() -> int:
    if not detectors_available():
        print(
            "Detector weights are missing from artifacts/detectors/. "
            "See docs/feature-ceiling-findings.md for the download commands.",
            file=sys.stderr,
        )
        return 1

    _X, y, _groups, _views, records, sealed = load_sealed_rows()

    if os.path.exists(CACHE_PATH):
        cached = np.load(CACHE_PATH, allow_pickle=True)
        if str(cached["trained_at"]) == sealed["trained_at"]:
            print(f"Cache already current for {sealed['trained_at']} — nothing to do.")
            return 0
        print("Cache is stale; re-extracting.")

    print(f"Sealed run {sealed['trained_at']}")
    print(f"Extracting {len(STRUCTURAL_FEATURE_NAMES)} structural features "
          f"over {len(records):,} thumbnails")

    rows = np.zeros((len(records), len(STRUCTURAL_FEATURE_NAMES)), dtype=np.float64)
    failures = 0
    start = time.time()

    for i, record in enumerate(records):
        image = cv2.imread(os.path.join(THUMBNAIL_DIR, f"{record['video_id']}.jpg"))
        if image is None:
            # load_sealed_rows already asserted the file exists, so this is a
            # decode failure. Leaving the row at zero keeps the alignment.
            failures += 1
        else:
            rows[i] = structural_vector(extract_structural_features(image))

        if (i + 1) % 2000 == 0:
            elapsed = time.time() - start
            rate = (i + 1) / elapsed
            print(
                f"  {i + 1:>6,}/{len(records):,}  {elapsed / 60:.1f} min elapsed, "
                f"{(len(records) - i - 1) / rate / 60:.1f} min left",
                flush=True,
            )

    elapsed = time.time() - start
    print(f"Extracted {rows.shape} in {elapsed / 60:.1f} min ({failures} decode failures)")

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    np.savez(
        CACHE_PATH,
        S=rows,
        y=y,
        names=np.array(STRUCTURAL_FEATURE_NAMES),
        trained_at=sealed["trained_at"],
        decode_failures=failures,
    )
    print(f"Saved -> {CACHE_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
