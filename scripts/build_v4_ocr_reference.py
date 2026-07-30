"""Build the optional frozen OCR reference used by the v4 rubric.

Only thumbnails with a detected text region enter the OCR reference
distribution. No-text thumbnails receive full credit at scoring time by
contract and therefore must not dilute the recognized-text distribution.
The local Tesseract executable is required; no detector proxy or title text is
substituted when it is absent.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from thumbnail_signal.v4.config import project_root, sha256_file
from thumbnail_signal.v4.ocr import (
    TesseractRecognizer,
    ocr_word_count_fit,
    title_nonduplication,
)

REFERENCE_NAMES = ("ocr_word_count_fit", "ocr_title_nonduplication")


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--force",
        action="store_true",
        help="Rebuild even when the current artifact hashes match.",
    )
    return parser.parse_args()


def _rows(root: Path) -> list[dict[str, Any]]:
    payload = json.loads(
        (root / "artifacts/data/training_set.json").read_text(encoding="utf-8")
    )
    if not isinstance(payload, list):
        raise TypeError("training_set.json must contain a list")
    return [dict(row) for row in payload]


def _text_presence(root: Path, expected_rows: int) -> np.ndarray:
    with np.load(
        root / "artifacts/diagnostics/structural-cache.npz",
        allow_pickle=False,
    ) as payload:
        names = [str(name) for name in payload["names"]]
        matrix = np.asarray(payload["S"], dtype=np.float64)
    if matrix.shape[0] != expected_rows:
        raise ValueError(
            "The structural cache is not aligned with the sealed training set."
        )
    index = names.index("textd_box_count")
    return matrix[:, index] > 0


def _tesseract_version(executable: str) -> str:
    completed = subprocess.run(
        [executable, "--version"],
        capture_output=True,
        check=False,
        text=True,
        timeout=10,
    )
    return (completed.stdout or completed.stderr).splitlines()[0].strip()


def main() -> int:
    args = _arguments()
    root = project_root()
    output_dir = root / "artifacts/v4"
    output_path = output_dir / "ocr-reference.npz"
    metadata_path = output_dir / "ocr-reference.json"
    training_path = root / "artifacts/data/training_set.json"
    structural_path = root / "artifacts/diagnostics/structural-cache.npz"
    training_hash = sha256_file(training_path)
    structural_hash = sha256_file(structural_path)

    recognizer = TesseractRecognizer()
    if not recognizer.executable:
        print(
            "Tesseract is unavailable. No OCR values were substituted.",
            file=sys.stderr,
        )
        return 2
    version = _tesseract_version(recognizer.executable)

    if output_path.exists() and metadata_path.exists() and not args.force:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        if (
            metadata.get("training_set_sha256") == training_hash
            and metadata.get("structural_reference_sha256") == structural_hash
            and metadata.get("engine_version") == version
        ):
            print("The frozen v4 OCR reference already matches its inputs.")
            return 0

    rows = _rows(root)
    text_present = _text_presence(root, len(rows))
    values = np.full((len(rows), len(REFERENCE_NAMES)), np.nan, dtype=np.float32)
    failures = 0
    recognized = 0
    started = time.time()
    indices = np.flatnonzero(text_present)
    for progress, index_value in enumerate(indices, start=1):
        index = int(index_value)
        row = rows[index]
        image = cv2.imread(
            str(root / "artifacts/thumbnails" / f"{row['video_id']}.jpg")
        )
        if image is None:
            failures += 1
            continue
        result = recognizer.recognize(image)
        if not result.available:
            failures += 1
            continue
        values[index, 0] = ocr_word_count_fit(result.words)
        values[index, 1] = title_nonduplication(
            result.words, str(row.get("title") or "")
        )
        recognized += 1
        if progress % 1000 == 0:
            elapsed = max(time.time() - started, 1e-6)
            rate = progress / elapsed
            remaining = (len(indices) - progress) / rate / 60
            print(
                f"  OCR {progress:>6,}/{len(indices):,} · "
                f"{remaining:.1f} min remaining",
                flush=True,
            )

    if recognized == 0:
        print("OCR recognized no text; refusing to write an empty reference.")
        return 3

    output_dir.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        output_path,
        values=values,
        names=np.asarray(REFERENCE_NAMES),
        video_ids=np.asarray([str(row["video_id"]) for row in rows]),
        text_present=text_present,
        engine="tesseract-psm11-eng",
        engine_version=version,
        training_set_sha256=training_hash,
        structural_reference_sha256=structural_hash,
    )
    metadata = {
        "schema_version": "4.0.0",
        "engine": "tesseract-psm11-eng",
        "engine_version": version,
        "rows": len(rows),
        "text_present_rows": int(text_present.sum()),
        "recognized_rows": recognized,
        "failures": failures,
        "training_set_sha256": training_hash,
        "structural_reference_sha256": structural_hash,
        "ocr_reference_sha256": sha256_file(output_path),
        "substitution_used": False,
    }
    metadata_path.write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"Saved {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
