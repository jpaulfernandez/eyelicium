"""Optional deterministic OCR recognition used by the v4 rubric.

Text geometry is always produced by the frozen DB detector. Recognition is a
separate evidence dimension and is marked unavailable when the pinned local
Tesseract executable is absent. The rubric never substitutes detector boxes or
title text for recognized image text.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass

import cv2
import numpy as np

_TOKEN = re.compile(r"[^\W_]+", re.UNICODE)


@dataclass(frozen=True)
class OcrResult:
    available: bool
    text: str
    words: tuple[str, ...]
    engine: str
    reason: str | None = None


def normalized_tokens(text: str) -> tuple[str, ...]:
    return tuple(token.casefold() for token in _TOKEN.findall(text or ""))


def title_nonduplication(ocr_words: Sequence[str], title: str) -> float:
    """One minus OCR/title token overlap.

    No on-image text is fully non-duplicative. When image text exists, the
    denominator is the set of recognized image tokens, so repeating every
    thumbnail word in the title scores zero even when the title has extra text.
    """
    image_tokens = {word.casefold() for word in ocr_words if word}
    if not image_tokens:
        return 1.0
    title_tokens = set(normalized_tokens(title))
    overlap = len(image_tokens & title_tokens) / len(image_tokens)
    return float(1.0 - overlap)


def ocr_word_count_fit(words: Sequence[str]) -> float:
    """Research-rubric fit for a short text treatment.

    The no-text case is full credit by product contract. One through five words
    receive full raw credit; longer text tapers to zero at twelve words. This
    raw value still needs a versioned corpus distribution before it contributes
    a signed percentile.
    """
    count = len([word for word in words if word])
    if count <= 5:
        return 1.0
    return float(max(0.0, 1.0 - (count - 5) / 7.0))


class TesseractRecognizer:
    """Recognize sparse thumbnail text through a local Tesseract binary."""

    def __init__(self, executable: str | None = None, *, language: str = "eng"):
        self.executable = executable or shutil.which("tesseract")
        self.language = language

    def recognize(self, image_bgr: np.ndarray) -> OcrResult:
        if not self.executable:
            return OcrResult(
                available=False,
                text="",
                words=(),
                engine="tesseract-unavailable",
                reason="OCR recognition is unavailable on this server.",
            )

        success, encoded = cv2.imencode(".png", image_bgr)
        if not success:
            return OcrResult(
                available=False,
                text="",
                words=(),
                engine="tesseract",
                reason="The thumbnail could not be encoded for OCR.",
            )

        try:
            completed = subprocess.run(
                [
                    self.executable,
                    "stdin",
                    "stdout",
                    "--psm",
                    "11",
                    "-l",
                    self.language,
                ],
                input=encoded.tobytes(),
                capture_output=True,
                check=False,
                timeout=20,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return OcrResult(
                available=False,
                text="",
                words=(),
                engine="tesseract",
                reason=f"OCR recognition failed: {type(exc).__name__}.",
            )

        if completed.returncode != 0:
            return OcrResult(
                available=False,
                text="",
                words=(),
                engine="tesseract",
                reason="OCR recognition returned a non-zero status.",
            )
        text = completed.stdout.decode("utf-8", errors="replace").strip()
        return OcrResult(
            available=True,
            text=text,
            words=normalized_tokens(text),
            engine="tesseract-psm11-eng",
        )
