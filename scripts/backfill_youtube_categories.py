"""Backfill official YouTube category labels without rewriting locked datasets.

The existing collection request already asks ``videos.list`` for ``snippet``.
This script repeats that inexpensive batched lookup for the V5 target rows and
writes a versioned sidecar rather than mutating ``training_set.json`` or
``enriched_videos.json``. Deleted and private videos are recorded as unresolved
so reruns are resumable and do not spend quota on them again by default.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from thumbnail_signal.collect.statistics import BATCH_SIZE, get_api_key
from thumbnail_signal.v4.config import load_yaml, project_root, sha256_file
from thumbnail_signal.v4.labels import build_causal_targets

SCHEMA_VERSION = "thumbnail-signal-youtube-category-labels-v1"
DEFAULT_OUTPUT = "artifacts/v5/youtube-category-labels.json"
YOUTUBE_API_BASE = "https://www.googleapis.com/youtube/v3"


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default=DEFAULT_OUTPUT)
    parser.add_argument("--region-code", default="US")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--retry-unresolved", action="store_true")
    parser.add_argument("--checkpoint-every", type=int, default=20)
    return parser.parse_args()


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _target_video_ids(root: Path) -> tuple[list[str], dict[str, str]]:
    training_path = root / "artifacts/data/training_set.json"
    enriched_path = root / "artifacts/data/enriched_videos.json"
    config_path = root / "config/v4/empirical.yaml"
    config = load_yaml(str(config_path))
    training = [dict(row) for row in _load_json(training_path)]
    enriched = [dict(row) for row in _load_json(enriched_path)]
    evaluation_as_of = datetime.fromisoformat(str(config["evaluation_as_of"]))
    targets = {
        str(row["video_id"])
        for row in build_causal_targets(enriched, now=evaluation_as_of)
        if row.get("target_y") is not None
    }
    ordered = [
        str(row["video_id"]) for row in training if str(row["video_id"]) in targets
    ]
    hashes = {
        str(training_path.relative_to(root)): sha256_file(training_path),
        str(enriched_path.relative_to(root)): sha256_file(enriched_path),
        str(config_path.relative_to(root)): sha256_file(config_path),
    }
    return ordered, hashes


def _empty_artifact(
    *,
    requested_ids: list[str],
    hashes: dict[str, str],
    region_code: str,
) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": None,
        "complete": False,
        "source": {
            "api": "YouTube Data API v3",
            "endpoint": "videos.list",
            "part": "snippet",
            "field": "snippet.categoryId",
            "category_endpoint": "videoCategories.list",
            "region_code": region_code,
        },
        "requested_video_count": len(requested_ids),
        "resolved_video_count": 0,
        "unresolved_video_count": 0,
        "input_hashes": hashes,
        "category_titles": {},
        "labels": {},
        "unresolved_video_ids": [],
    }


def _write_artifact(path: Path, artifact: dict[str, Any]) -> None:
    labels = {
        str(key): str(value)
        for key, value in sorted(dict(artifact.get("labels", {})).items())
    }
    unresolved = sorted({str(value) for value in artifact["unresolved_video_ids"]})
    artifact["labels"] = labels
    artifact["unresolved_video_ids"] = unresolved
    artifact["resolved_video_count"] = len(labels)
    artifact["unresolved_video_count"] = len(unresolved)
    artifact["generated_at"] = datetime.now(UTC).isoformat()
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + ".pending")
    pending.write_text(
        json.dumps(artifact, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    os.replace(pending, path)


def _request_json(
    client: httpx.Client,
    endpoint: str,
    params: dict[str, str],
) -> dict[str, Any]:
    for attempt in range(5):
        response = client.get(f"{YOUTUBE_API_BASE}/{endpoint}", params=params)
        if response.status_code not in {429, 500, 502, 503, 504}:
            if response.status_code == 403:
                raise RuntimeError(
                    "YouTube API returned 403; the quota may be exhausted or "
                    "the configured key may be rejected."
                )
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict):
                raise RuntimeError("YouTube API returned a non-object response.")
            return payload
        if attempt == 4:
            response.raise_for_status()
        time.sleep(min(2**attempt, 8))
    raise RuntimeError("YouTube API retry loop ended unexpectedly.")


def _category_titles(
    client: httpx.Client,
    *,
    api_key: str,
    region_code: str,
) -> dict[str, str]:
    payload = _request_json(
        client,
        "videoCategories",
        {
            "part": "snippet",
            "regionCode": region_code,
            "key": api_key,
        },
    )
    return {
        str(item["id"]): str(item.get("snippet", {}).get("title") or item["id"])
        for item in payload.get("items", [])
        if item.get("id") is not None
    }


def main() -> int:
    args = _arguments()
    if args.limit is not None and args.limit < 1:
        raise ValueError("--limit must be positive.")
    if args.checkpoint_every < 1:
        raise ValueError("--checkpoint-every must be positive.")

    root = project_root()
    output_path = root / str(args.output)
    requested_ids, hashes = _target_video_ids(root)
    artifact = _empty_artifact(
        requested_ids=requested_ids,
        hashes=hashes,
        region_code=str(args.region_code),
    )
    if output_path.exists() and not args.force:
        current = _load_json(output_path)
        if current.get("schema_version") != SCHEMA_VERSION:
            raise ValueError("The existing category sidecar has an unsupported schema.")
        if current.get("input_hashes") != hashes:
            raise ValueError(
                "The existing category sidecar was built from different inputs. "
                "Pass --force to rebuild it."
            )
        artifact.update(current)

    labels = {
        str(key): str(value) for key, value in dict(artifact.get("labels", {})).items()
    }
    unresolved = {str(value) for value in artifact.get("unresolved_video_ids", [])}
    if args.retry_unresolved:
        unresolved.clear()
    pending_ids = [
        video_id
        for video_id in requested_ids
        if video_id not in labels and video_id not in unresolved
    ]
    if args.limit is not None:
        pending_ids = pending_ids[: args.limit]

    api_key = get_api_key()
    if not api_key:
        raise RuntimeError(
            "YOUTUBE_API_KEY was not found in the environment or dotenv."
        )

    print(
        f"Official category backfill: {len(requested_ids):,} target rows, "
        f"{len(labels):,} cached, {len(pending_ids):,} to request.",
        flush=True,
    )
    with httpx.Client(timeout=30.0) as client:
        for batch_index, start in enumerate(
            range(0, len(pending_ids), BATCH_SIZE),
            start=1,
        ):
            batch = pending_ids[start : start + BATCH_SIZE]
            payload = _request_json(
                client,
                "videos",
                {
                    "part": "snippet",
                    "id": ",".join(batch),
                    "key": api_key,
                },
            )
            returned = {
                str(item["id"]): str(item.get("snippet", {}).get("categoryId"))
                for item in payload.get("items", [])
                if item.get("id") is not None
                and item.get("snippet", {}).get("categoryId") is not None
            }
            labels.update(returned)
            unresolved.update(set(batch) - set(returned))
            artifact["labels"] = labels
            artifact["unresolved_video_ids"] = sorted(unresolved)
            if batch_index % args.checkpoint_every == 0:
                _write_artifact(output_path, artifact)
                print(
                    f"  requested {min(start + BATCH_SIZE, len(pending_ids)):,}/"
                    f"{len(pending_ids):,}",
                    flush=True,
                )

        artifact["category_titles"] = _category_titles(
            client,
            api_key=api_key,
            region_code=str(args.region_code),
        )

    remaining = set(requested_ids) - set(labels) - unresolved
    artifact["labels"] = labels
    artifact["unresolved_video_ids"] = sorted(unresolved)
    artifact["complete"] = not remaining and args.limit is None
    _write_artifact(output_path, artifact)
    print(
        f"Saved {output_path.relative_to(root)}: {len(labels):,} resolved, "
        f"{len(unresolved):,} unresolved, complete={artifact['complete']}.",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (
        FileNotFoundError,
        TypeError,
        ValueError,
        RuntimeError,
        httpx.HTTPError,
    ) as exc:
        print(str(exc))
        raise SystemExit(2) from exc
