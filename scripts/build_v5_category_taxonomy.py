"""Derive the product-category to official-YouTube-category mixture empirically.

A hand-written one-to-one map would be wrong. Creators do not reliably pick the
"correct" official category: travel channels label themselves People & Blogs
more often than Travel & Events. This script measures what each product
category actually uses, weighting every channel equally so a single prolific
uploader cannot define a convention on its own.

The resulting mixture lets the review compute a category-fit mass:

    fit(thumbnail) = sum over official categories c of
                     mixture_weight[c] * calibrated_model_probability[c]

which is then reported as a count position against the same quantity measured
across the category's own reference thumbnails.
"""

from __future__ import annotations

import json
import os
import sys
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from thumbnail_signal.v4.config import load_yaml, project_root, sha256_file

TAXONOMY_SCHEMA = "thumbnail-signal-v5-category-taxonomy-v1"
CATEGORY_LABEL_SCHEMA = "thumbnail-signal-youtube-category-labels-v1"

MINIMUM_ROWS = 500
MINIMUM_CHANNELS = 8


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + ".pending")
    pending.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    os.replace(pending, path)


def _channel_weighted_mixture(
    per_channel: dict[str, dict[str, int]],
) -> dict[str, float]:
    """Average each channel's own official-category shares.

    Weighting by channel rather than by row stops one prolific uploader from
    defining the mixture for an entire product category.
    """
    accumulated: dict[str, float] = defaultdict(float)
    for counts in per_channel.values():
        total = sum(counts.values())
        if total <= 0:
            continue
        for official, count in counts.items():
            accumulated[official] += count / total
    channels = len(per_channel)
    if channels == 0:
        return {}
    mixture = {
        official: value / channels for official, value in accumulated.items()
    }
    mass = sum(mixture.values())
    if mass <= 0:
        return {}
    return {
        official: value / mass
        for official, value in sorted(
            mixture.items(), key=lambda item: (-item[1], item[0])
        )
    }


def main() -> int:
    root = project_root()
    framework_path = root / "config/v5/framework.yaml"
    framework = load_yaml("config/v5/framework.yaml")
    multitask = load_yaml("config/v5/multitask.yaml")

    training_path = root / str(
        framework["category_reference"]["training_rows_artifact"]
    )
    label_path = root / str(multitask["targets"]["classification"]["sidecar"])
    evaluation_path = root / str(multitask["artifacts"]["evaluation"])
    output_path = root / "artifacts/v5/category-taxonomy.json"

    labels_artifact = _json(label_path)
    if labels_artifact.get("schema_version") != CATEGORY_LABEL_SCHEMA:
        raise ValueError("The official category sidecar schema is unsupported.")
    official_labels = {
        str(video_id): str(category_id)
        for video_id, category_id in dict(labels_artifact["labels"]).items()
    }
    official_titles = {
        str(key): str(value)
        for key, value in dict(labels_artifact.get("category_titles", {})).items()
    }

    evaluation = _json(evaluation_path)
    modelled = [str(value) for value in evaluation["dataset"]["category_order"]]

    training = _json(training_path)
    if not isinstance(training, list):
        raise TypeError("The frozen training rows must contain a list.")

    per_category: dict[str, dict[str, dict[str, int]]] = defaultdict(
        lambda: defaultdict(lambda: defaultdict(int))
    )
    for row in training:
        product = row.get("category")
        official = official_labels.get(str(row.get("video_id")))
        if not product or official is None:
            continue
        # Only official categories the classifier can actually emit are usable.
        if official not in modelled:
            continue
        per_category[str(product)][str(row["channel_id"])][official] += 1

    configured = dict(framework["categories"])
    categories: dict[str, Any] = {}
    for key in configured:
        per_channel = per_category.get(key, {})
        rows = sum(sum(counts.values()) for counts in per_channel.values())
        channels = len(per_channel)
        mixture = _channel_weighted_mixture(per_channel)
        supported = rows >= MINIMUM_ROWS and channels >= MINIMUM_CHANNELS
        dominant_channel_share = 0.0
        if rows > 0:
            dominant = max(
                (sum(counts.values()) for counts in per_channel.values()),
                default=0,
            )
            dominant_channel_share = dominant / rows
        categories[key] = {
            "label": str(configured[key]["label"]),
            "rows": rows,
            "channels": channels,
            "supported": supported,
            "unsupported_reason": (
                None
                if supported
                else (
                    "This category does not yet have enough measured channels "
                    "for a fair category comparison."
                )
            ),
            "dominant_channel_share": round(dominant_channel_share, 4),
            "mixture": {
                official: round(weight, 6) for official, weight in mixture.items()
            },
            "mixture_labels": {
                official: official_titles.get(official, official)
                for official in mixture
            },
            "primary_official_category": (
                next(iter(mixture), None) if mixture else None
            ),
        }

    # The general reference pools every measured channel.
    pooled: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for per_channel in per_category.values():
        for channel, counts in per_channel.items():
            for official, count in counts.items():
                pooled[channel][official] += count
    general_mixture = _channel_weighted_mixture(pooled)
    if "general" in categories:
        categories["general"].update(
            {
                "rows": sum(sum(c.values()) for c in pooled.values()),
                "channels": len(pooled),
                "supported": True,
                "unsupported_reason": None,
                "mixture": {
                    official: round(weight, 6)
                    for official, weight in general_mixture.items()
                },
                "mixture_labels": {
                    official: official_titles.get(official, official)
                    for official in general_mixture
                },
                "primary_official_category": next(iter(general_mixture), None),
            }
        )

    payload = {
        "schema_version": TAXONOMY_SCHEMA,
        "version": str(framework["version"]),
        "created_at": datetime.now(UTC).isoformat(),
        "method": "channel_weighted_empirical_mixture",
        "view_labels_used": False,
        "performance_labels_used": False,
        "minimum_rows": MINIMUM_ROWS,
        "minimum_channels": MINIMUM_CHANNELS,
        "modelled_official_categories": modelled,
        "official_category_titles": official_titles,
        "categories": categories,
        "sources": {
            "framework_config": {
                "path": "config/v5/framework.yaml",
                "sha256": sha256_file(framework_path),
            },
            "training_rows": {
                "path": str(training_path.relative_to(root)),
                "sha256": sha256_file(training_path),
            },
            "category_labels": {
                "path": str(label_path.relative_to(root)),
                "sha256": sha256_file(label_path),
            },
            "multitask_evaluation": {
                "path": str(evaluation_path.relative_to(root)),
                "sha256": sha256_file(evaluation_path),
            },
        },
    }
    _write_json(output_path, payload)

    print(f"Saved {output_path.relative_to(root)}")
    for key, entry in categories.items():
        mark = "ok " if entry["supported"] else "SKIP"
        top = entry["primary_official_category"]
        share = entry["mixture"].get(top, 0.0) if top else 0.0
        label = official_titles.get(str(top), str(top))
        print(
            f"  {mark} {key:<18} rows={entry['rows']:<6} ch={entry['channels']:<4} "
            f"top={label} {share:.0%}"
        )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FileNotFoundError, KeyError, TypeError, ValueError) as exc:
        print(str(exc))
        raise SystemExit(2) from exc
