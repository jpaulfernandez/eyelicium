"""Frozen CLIP semantic measurements for complementarity, hooks, and fit."""

from __future__ import annotations

import os
import threading
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np
from PIL import Image

from thumbnail_signal.v4.config import load_yaml


def _feature_tensor(output: Any) -> Any:
    """Return the projected CLIP feature tensor from a get_*_features result.

    transformers < 5 returned the projected tensor directly. transformers >= 5
    wraps it in BaseModelOutputWithPooling, where ``pooler_output`` is that same
    projected tensor.
    """
    pooled = getattr(output, "pooler_output", None)
    return output if pooled is None else pooled


def cosine_similarity(left: np.ndarray, right: np.ndarray) -> float:
    a = np.asarray(left, dtype=np.float64).reshape(-1)
    b = np.asarray(right, dtype=np.float64).reshape(-1)
    denominator = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denominator <= 1e-12:
        return 0.0
    return float(np.dot(a, b) / denominator)


@dataclass
class SemanticResult:
    values: dict[str, float]
    image_embedding: np.ndarray | None
    title_embedding: np.ndarray | None
    available: bool
    model_id: str
    model_revision: str
    reason: str | None = None


class FrozenClipEncoder:
    """Lazy CLIP encoder pinned to the revision in the v4 prompt artifact.

    By default the service uses only a model already present in the local
    Hugging Face cache. Set THUMBNAIL_SIGNAL_ALLOW_MODEL_DOWNLOAD=1 during a
    controlled artifact build to fetch the pinned revision.
    """

    def __init__(self) -> None:
        config = load_yaml("config/v4/hook-prompts.yaml")
        self.model_id = str(config["model_id"])
        self.model_revision = str(config["model_revision"])
        self.allow_download = os.environ.get(
            "THUMBNAIL_SIGNAL_ALLOW_MODEL_DOWNLOAD", ""
        ).strip().lower() in {"1", "true", "yes"}
        self._model: Any = None
        self._processor: Any = None
        self._load_error: str | None = None
        self._load_lock = threading.RLock()

    def _load(self) -> bool:
        with self._load_lock:
            if self._model is not None and self._processor is not None:
                return True
            if self._load_error is not None:
                return False
            try:
                from transformers import CLIPModel, CLIPProcessor

                self._processor = CLIPProcessor.from_pretrained(
                    self.model_id,
                    revision=self.model_revision,
                    local_files_only=not self.allow_download,
                )
                self._model = CLIPModel.from_pretrained(
                    self.model_id,
                    revision=self.model_revision,
                    local_files_only=not self.allow_download,
                )
                self._model.eval()
                for parameter in self._model.parameters():
                    parameter.requires_grad_(False)
                return True
            except (ImportError, OSError, RuntimeError, ValueError) as exc:
                self._load_error = (
                    f"Frozen CLIP is unavailable: {type(exc).__name__}. "
                    "No semantic score was substituted."
                )
                return False

    @property
    def reason(self) -> str | None:
        self._load()
        return self._load_error

    def encode_image(self, image_bgr: np.ndarray) -> np.ndarray | None:
        if not self._load():
            return None
        import torch

        rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
        image = Image.fromarray(rgb)
        inputs = self._processor(images=image, return_tensors="pt")
        with torch.inference_mode():
            embedding = _feature_tensor(self._model.get_image_features(**inputs))
        vector = embedding[0].detach().cpu().numpy().astype(np.float64)
        norm = np.linalg.norm(vector)
        return vector / norm if norm > 0 else vector

    def encode_texts(self, texts: Iterable[str]) -> list[np.ndarray] | None:
        if not self._load():
            return None
        import torch

        values = list(texts)
        inputs = self._processor(
            text=values, return_tensors="pt", padding=True, truncation=True
        )
        with torch.inference_mode():
            embeddings = _feature_tensor(self._model.get_text_features(**inputs))
        matrix = embeddings.detach().cpu().numpy().astype(np.float64)
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        matrix = matrix / np.maximum(norms, 1e-12)
        return [row for row in matrix]


class SemanticMeasurer:
    def __init__(self, encoder: FrozenClipEncoder | None = None) -> None:
        self.encoder = encoder or FrozenClipEncoder()
        self.prompts = load_yaml("config/v4/hook-prompts.yaml")

    def measure(
        self,
        image_bgr: np.ndarray,
        title: str,
        *,
        niche: str | None = None,
        recent_channel_embeddings: list[np.ndarray] | None = None,
    ) -> SemanticResult:
        niche_key = (
            niche if niche in self.prompts["niches"] else self.prompts["default_niche"]
        )
        niche_config = self.prompts["niches"][niche_key]
        image_embedding = self.encoder.encode_image(image_bgr)
        if image_embedding is None:
            return SemanticResult(
                values={},
                image_embedding=None,
                title_embedding=None,
                available=False,
                model_id=self.encoder.model_id,
                model_revision=self.encoder.model_revision,
                reason=self.encoder.reason,
            )

        hook_positive = list(niche_config["hook"]["positive"])
        hook_negative = list(niche_config["hook"]["negative"])
        fit_prompts = list(niche_config["fit"])
        texts = [title, *hook_positive, *hook_negative, *fit_prompts]
        text_embeddings = self.encoder.encode_texts(texts)
        if text_embeddings is None:
            return SemanticResult(
                values={},
                image_embedding=image_embedding,
                title_embedding=None,
                available=False,
                model_id=self.encoder.model_id,
                model_revision=self.encoder.model_revision,
                reason=self.encoder.reason,
            )

        title_embedding = text_embeddings[0]
        cursor = 1
        positive_embeddings = text_embeddings[cursor : cursor + len(hook_positive)]
        cursor += len(hook_positive)
        negative_embeddings = text_embeddings[cursor : cursor + len(hook_negative)]
        cursor += len(hook_negative)
        fit_embeddings = text_embeddings[cursor:]

        positive = float(
            np.mean(
                [cosine_similarity(image_embedding, row) for row in positive_embeddings]
            )
        )
        negative = float(
            np.mean(
                [cosine_similarity(image_embedding, row) for row in negative_embeddings]
            )
        )
        values = {
            "clip_image_title_alignment": cosine_similarity(
                image_embedding, title_embedding
            ),
            "clip_visual_hook": positive - negative,
            "clip_niche_similarity": float(
                np.mean(
                    [cosine_similarity(image_embedding, row) for row in fit_embeddings]
                )
            ),
        }
        if recent_channel_embeddings:
            values["clip_recent_channel_similarity"] = float(
                np.mean(
                    [
                        cosine_similarity(image_embedding, recent)
                        for recent in recent_channel_embeddings
                    ]
                )
            )

        return SemanticResult(
            values=values,
            image_embedding=image_embedding,
            title_embedding=title_embedding,
            available=True,
            model_id=self.encoder.model_id,
            model_revision=self.encoder.model_revision,
        )
