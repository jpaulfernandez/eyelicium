"""Build the frozen CLIP reference and embedding artifacts for v4.

This is an explicit, resumable-by-artifact build step rather than a service
side effect. It reads the sealed 42,488-row training set and cached thumbnails,
uses the model id and immutable revision in ``config/v4/hook-prompts.yaml``,
and writes:

* ``artifacts/v4/semantic-reference.npz`` for rubric percentiles.
* ``artifacts/v4/clip-embeddings.npz`` for the ablation study.
* ``artifacts/v4/semantic-reference.json`` for hashes and provenance.

The script never uses view labels while constructing semantic measurements.
Recent-channel similarity uses only earlier thumbnails from the same channel.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from thumbnail_signal.v4.config import (
    load_yaml,
    project_root,
    sha256_file,
)
from thumbnail_signal.v4.semantics import (
    FrozenClipEncoder,
    cosine_similarity,
)

REFERENCE_NAMES = (
    "clip_image_title_alignment",
    "clip_visual_hook",
    "clip_niche_similarity",
    "clip_recent_channel_similarity",
)
HISTORY_WINDOW = 50


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--force",
        action="store_true",
        help="Rebuild even when the current artifact hashes match.",
    )
    parser.add_argument(
        "--allow-download",
        action="store_true",
        help="Allow the pinned Hugging Face revision to be downloaded.",
    )
    parser.add_argument(
        "--text-batch-size",
        type=int,
        default=128,
        help="Number of titles encoded per frozen CLIP text batch.",
    )
    return parser.parse_args()


def _load_rows(root: Path) -> list[dict[str, Any]]:
    payload = json.loads(
        (root / "artifacts/data/training_set.json").read_text(encoding="utf-8")
    )
    if not isinstance(payload, list):
        raise TypeError("training_set.json must contain a list")
    return [dict(row) for row in payload]


def _prompt_vectors(
    encoder: FrozenClipEncoder, config: dict[str, Any]
) -> dict[str, dict[str, list[np.ndarray]]]:
    result: dict[str, dict[str, list[np.ndarray]]] = {}
    for niche, niche_config in config["niches"].items():
        positive = list(niche_config["hook"]["positive"])
        negative = list(niche_config["hook"]["negative"])
        fit = list(niche_config["fit"])
        vectors = encoder.encode_texts([*positive, *negative, *fit])
        if vectors is None:
            raise RuntimeError(encoder.reason or "CLIP prompt encoding failed")
        positive_end = len(positive)
        negative_end = positive_end + len(negative)
        result[str(niche)] = {
            "positive": vectors[:positive_end],
            "negative": vectors[positive_end:negative_end],
            "fit": vectors[negative_end:],
        }
    return result


def _encode_titles(
    encoder: FrozenClipEncoder,
    rows: list[dict[str, Any]],
    *,
    batch_size: int,
) -> np.ndarray:
    encoded: list[np.ndarray] = []
    for start in range(0, len(rows), batch_size):
        titles = [
            str(row.get("title") or "") for row in rows[start : start + batch_size]
        ]
        vectors = encoder.encode_texts(titles)
        if vectors is None:
            raise RuntimeError(encoder.reason or "CLIP title encoding failed")
        encoded.extend(vectors)
        if len(encoded) % 2048 < batch_size:
            print(f"  titles {len(encoded):>6,}/{len(rows):,}", flush=True)
    return np.asarray(encoded, dtype=np.float32)


def _encode_images(
    encoder: FrozenClipEncoder,
    rows: list[dict[str, Any]],
    root: Path,
) -> tuple[np.ndarray, list[int]]:
    vectors: list[np.ndarray | None] = []
    failures: list[int] = []
    started = time.time()
    dimension: int | None = None
    for index, row in enumerate(rows):
        image_path = root / "artifacts/thumbnails" / f"{row['video_id']}.jpg"
        image = cv2.imread(str(image_path))
        vector = encoder.encode_image(image) if image is not None else None
        if vector is None:
            failures.append(index)
        else:
            dimension = len(vector)
        vectors.append(vector)
        if (index + 1) % 1000 == 0:
            elapsed = max(time.time() - started, 1e-6)
            rate = (index + 1) / elapsed
            remaining = (len(rows) - index - 1) / rate / 60
            print(
                f"  images {index + 1:>6,}/{len(rows):,} · "
                f"{remaining:.1f} min remaining",
                flush=True,
            )
    if dimension is None:
        raise RuntimeError(encoder.reason or "No thumbnail produced a CLIP embedding")
    matrix = np.full((len(rows), dimension), np.nan, dtype=np.float32)
    for index, vector in enumerate(vectors):
        if vector is not None:
            matrix[index] = np.asarray(vector, dtype=np.float32)
    return matrix, failures


def _semantic_values(
    rows: list[dict[str, Any]],
    image_embeddings: np.ndarray,
    title_embeddings: np.ndarray,
    prompts: dict[str, dict[str, list[np.ndarray]]],
    default_niche: str,
) -> np.ndarray:
    values = np.full((len(rows), len(REFERENCE_NAMES)), np.nan, dtype=np.float32)
    for index, row in enumerate(rows):
        image = image_embeddings[index]
        if not np.isfinite(image).all():
            continue
        title = title_embeddings[index]
        niche = str(row.get("category") or default_niche)
        niche_prompts = prompts.get(niche, prompts[default_niche])
        positive = np.mean(
            [cosine_similarity(image, vector) for vector in niche_prompts["positive"]]
        )
        negative = np.mean(
            [cosine_similarity(image, vector) for vector in niche_prompts["negative"]]
        )
        fit = np.mean(
            [cosine_similarity(image, vector) for vector in niche_prompts["fit"]]
        )
        values[index, 0] = cosine_similarity(image, title)
        values[index, 1] = positive - negative
        values[index, 2] = fit

    by_channel: dict[str, list[int]] = defaultdict(list)
    for index, row in enumerate(rows):
        by_channel[str(row.get("channel_id") or "")].append(index)
    for indices in by_channel.values():
        indices.sort(
            key=lambda index: (
                str(rows[index].get("published_at") or ""),
                str(rows[index].get("video_id") or ""),
            )
        )
        history: list[np.ndarray] = []
        for index in indices:
            image = image_embeddings[index]
            if np.isfinite(image).all() and history:
                values[index, 3] = np.mean(
                    [
                        cosine_similarity(image, previous)
                        for previous in history[-HISTORY_WINDOW:]
                    ]
                )
            if np.isfinite(image).all():
                history.append(image)
    return values


def _current(
    metadata_path: Path,
    *,
    training_hash: str,
    config_hash: str,
    model_revision: str,
) -> bool:
    if not metadata_path.exists():
        return False
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return False
    return bool(
        metadata.get("training_set_sha256") == training_hash
        and metadata.get("hook_prompts_sha256") == config_hash
        and metadata.get("model_revision") == model_revision
        and (metadata_path.parent / "semantic-reference.npz").exists()
        and (metadata_path.parent / "clip-embeddings.npz").exists()
    )


def main() -> int:
    args = _arguments()
    if args.text_batch_size < 1:
        raise ValueError("--text-batch-size must be positive")
    if args.allow_download:
        os.environ["THUMBNAIL_SIGNAL_ALLOW_MODEL_DOWNLOAD"] = "1"

    root = project_root()
    output_dir = root / "artifacts/v4"
    metadata_path = output_dir / "semantic-reference.json"
    prompt_path = root / "config/v4/hook-prompts.yaml"
    training_path = root / "artifacts/data/training_set.json"
    prompt_config = load_yaml("config/v4/hook-prompts.yaml")
    training_hash = sha256_file(training_path)
    config_hash = sha256_file(prompt_path)
    revision = str(prompt_config["model_revision"])
    if not args.force and _current(
        metadata_path,
        training_hash=training_hash,
        config_hash=config_hash,
        model_revision=revision,
    ):
        print("The frozen v4 semantic artifacts already match their inputs.")
        return 0

    rows = _load_rows(root)
    encoder = FrozenClipEncoder()
    prompts = _prompt_vectors(encoder, prompt_config)
    print(f"Encoding {len(rows):,} titles with {encoder.model_id}@{revision}")
    title_embeddings = _encode_titles(encoder, rows, batch_size=args.text_batch_size)
    print(f"Encoding {len(rows):,} cached thumbnails")
    image_embeddings, failures = _encode_images(encoder, rows, root)
    values = _semantic_values(
        rows,
        image_embeddings,
        title_embeddings,
        prompts,
        str(prompt_config["default_niche"]),
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    video_ids = np.asarray([str(row["video_id"]) for row in rows])
    np.savez_compressed(
        output_dir / "semantic-reference.npz",
        values=values,
        names=np.asarray(REFERENCE_NAMES),
        video_ids=video_ids,
        model_id=encoder.model_id,
        model_revision=revision,
        training_set_sha256=training_hash,
        hook_prompts_sha256=config_hash,
    )
    np.savez_compressed(
        output_dir / "clip-embeddings.npz",
        image_embeddings=image_embeddings,
        title_embeddings=title_embeddings,
        video_ids=video_ids,
        model_id=encoder.model_id,
        model_revision=revision,
        training_set_sha256=training_hash,
        hook_prompts_sha256=config_hash,
    )
    metadata = {
        "schema_version": "4.0.0",
        "model_id": encoder.model_id,
        "model_revision": revision,
        "rows": len(rows),
        "decode_failures": len(failures),
        "failed_video_ids": [str(rows[index]["video_id"]) for index in failures],
        "history_window": HISTORY_WINDOW,
        "training_set_sha256": training_hash,
        "hook_prompts_sha256": config_hash,
        "semantic_reference_sha256": sha256_file(output_dir / "semantic-reference.npz"),
        "clip_embeddings_sha256": sha256_file(output_dir / "clip-embeddings.npz"),
        "view_labels_used": False,
    }
    metadata_path.write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"Saved frozen v4 semantic artifacts in {output_dir}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FileNotFoundError, OSError, RuntimeError, TypeError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(2) from exc
