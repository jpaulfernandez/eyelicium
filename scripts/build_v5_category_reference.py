"""Build the label-free V5 category-reference manifest.

The large score distributions remain frozen in the preserved V4 artifact. This
manifest verifies that source by hash and publishes support counts plus
criterion quartiles for the V5 API and interface.
"""

from __future__ import annotations

import json
import os
import sys
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from thumbnail_signal.v4.config import load_yaml, project_root, sha256_file
from thumbnail_signal.v5.category import CATEGORY_ARTIFACT_SCHEMA


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _quantiles(values: list[float]) -> dict[str, float]:
    finite = np.asarray(values, dtype=np.float64)
    finite = finite[np.isfinite(finite)]
    if finite.size < 4:
        raise ValueError("Every published reference needs at least four scores.")
    q1, median, q3 = np.percentile(finite, [25, 50, 75])
    return {
        "q1": round(float(q1), 4),
        "median": round(float(median), 4),
        "q3": round(float(q3), 4),
    }


def main() -> int:
    root = project_root()
    config_path = root / "config/v5/framework.yaml"
    config = load_yaml("config/v5/framework.yaml")
    category_config = config["category_reference"]
    distribution_path = root / str(category_config["distribution_artifact"])
    training_path = root / str(category_config["training_rows_artifact"])
    output_path = root / str(category_config["artifact"])

    distributions = _json(distribution_path)
    training = _json(training_path)
    if not isinstance(training, list):
        raise TypeError("The frozen training rows must contain a list.")
    niches = distributions.get("niches")
    if not isinstance(niches, dict):
        raise TypeError("The frozen category distributions must contain niches.")
    if distributions.get("view_labels_used") is not False:
        raise ValueError("Category framework references must be label-free.")
    if distributions.get("performance_labels_used") is not False:
        raise ValueError("V5 category references must not use performance labels.")

    row_counts: dict[str, int] = defaultdict(int)
    channel_ids: dict[str, set[str]] = defaultdict(set)
    all_channels: set[str] = set()
    for row in training:
        if not isinstance(row, dict):
            continue
        key = str(row.get("category") or "general")
        channel = str(row.get("channel_id") or "")
        row_counts[key] += 1
        if channel:
            channel_ids[key].add(channel)
            all_channels.add(channel)

    minimum_rows = int(category_config["minimum_rows"])
    minimum_channels = int(category_config["minimum_channels"])
    fallback = str(category_config["fallback_category"])
    categories: dict[str, Any] = {}
    for key, definition in config["categories"].items():
        raw = niches.get(key)
        if not isinstance(raw, dict) or not isinstance(raw.get("overall"), list):
            raise TypeError(f"The frozen distributions have no {key} reference.")
        rows = len(raw["overall"])
        channels = len(all_channels) if key == fallback else len(channel_ids[key])
        supported = key == fallback or (
            rows >= minimum_rows and channels >= minimum_channels
        )
        categories[key] = {
            "label": str(definition["label"]),
            "rows": rows,
            "channels": channels,
            "supported": supported,
            "fallback_category": None if supported else fallback,
            "quantiles": {
                name: _quantiles(values)
                for name, values in raw.items()
                if isinstance(values, list)
            },
        }

    output = {
        "schema_version": CATEGORY_ARTIFACT_SCHEMA,
        "version": str(config["version"]),
        "created_at": datetime.now(UTC).isoformat(),
        "view_labels_used": False,
        "thumbnail_count": int(distributions.get("rows", len(training))),
        "minimum_support": {
            "rows": minimum_rows,
            "channels": minimum_channels,
        },
        "fallback_category": fallback,
        "framework_config_sha256": sha256_file(config_path),
        "rubric_config_sha256": sha256_file(
            root / str(config["rubric"]["source_config"])
        ),
        "sources": {
            "rubric": {
                "path": str(config["rubric"]["source_config"]),
                "sha256": sha256_file(
                    root / str(config["rubric"]["source_config"])
                ),
            },
            "distribution": {
                "path": str(distribution_path.relative_to(root)),
                "sha256": sha256_file(distribution_path),
            },
            "training_rows": {
                "path": str(training_path.relative_to(root)),
                "sha256": sha256_file(training_path),
            },
        },
        "categories": categories,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    pending = output_path.with_suffix(".json.pending")
    pending.write_text(
        json.dumps(output, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    os.replace(pending, output_path)
    print(
        f"Saved {len(categories)} V5 category references to "
        f"{output_path.relative_to(root)}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
