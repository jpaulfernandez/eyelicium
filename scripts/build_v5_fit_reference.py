"""Seal the reference distribution of category-fit mass per product category.

The classifier produces a fit mass for an uploaded thumbnail, but a raw mass is
not readable on its own. This builds the distribution it should be compared
with, so the interface can say "about 30 in 100 Technology thumbnails read as
more typically Technology than yours".

The distribution is built from *held-out* predictions. Scoring the training
corpus with its own model would make every reference thumbnail look more
typical than a genuine upload, and every creator would look unusual.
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
from thumbnail_signal.v5.taxonomy import CategoryTaxonomy, TaxonomyUnavailable

FIT_SCHEMA = "thumbnail-signal-v5-fit-reference-v1"
MINIMUM_ROWS = 200


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + ".pending")
    pending.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    os.replace(pending, path)


def main() -> int:
    root = project_root()
    framework = load_yaml("config/v5/framework.yaml")
    training_path = root / str(
        framework["category_reference"]["training_rows_artifact"]
    )
    oof_path = root / "artifacts/v5/multitask-oof-probabilities.npz"
    output_path = root / "artifacts/v5/category-fit-reference.json"
    if not oof_path.exists():
        raise FileNotFoundError(
            "Held-out probabilities are missing. Run "
            "`run_v5_multitask_experiment.py --force` first."
        )

    taxonomy = CategoryTaxonomy()
    held_out = np.load(oof_path, allow_pickle=True)
    probabilities = np.asarray(held_out["calibrated_probabilities"], dtype=np.float64)
    order = [str(value) for value in held_out["category_order"]]
    video_ids = [str(value) for value in held_out["video_ids"]]

    training = json.loads(training_path.read_text(encoding="utf-8"))
    product_by_video = {
        str(row["video_id"]): str(row.get("category") or "")
        for row in training
        if row.get("category")
    }

    by_category: dict[str, list[float]] = defaultdict(list)
    channels_by_category: dict[str, set[str]] = defaultdict(set)
    channel_ids = [str(value) for value in held_out["channel_ids"]]
    for index, video_id in enumerate(video_ids):
        product = product_by_video.get(video_id)
        if not product:
            continue
        try:
            mass = taxonomy.fit_mass(probabilities[index], product, order=order)
        except TaxonomyUnavailable:
            # A product category with no sealed mixture contributes no
            # reference mass. Skipping keeps the distribution honest.
            continue
        by_category[product].append(float(mass))
        channels_by_category[product].add(channel_ids[index])

    # The pooled distribution backs the general fallback.
    pooled: list[float] = []
    for values in by_category.values():
        pooled.extend(values)
    if pooled:
        by_category["general"] = pooled
        channels_by_category["general"] = set(channel_ids)

    categories: dict[str, Any] = {}
    for product, values in sorted(by_category.items()):
        array = np.asarray(values, dtype=np.float64)
        array = array[np.isfinite(array)]
        supported = array.size >= MINIMUM_ROWS
        entry: dict[str, Any] = {
            "rows": int(array.size),
            "channels": len(channels_by_category[product]),
            "supported": supported,
        }
        if supported:
            entry["quantiles"] = {
                str(q): round(float(np.percentile(array, q)), 6)
                for q in (1, 5, 10, 25, 50, 75, 90, 95, 99)
            }
            # Stored coarsely: the interface only needs a count position.
            entry["distribution"] = [
                round(float(value), 5)
                for value in np.percentile(array, np.arange(0, 101, 1))
            ]
        categories[product] = entry

    payload = {
        "schema_version": FIT_SCHEMA,
        "version": str(framework["version"]),
        "created_at": datetime.now(UTC).isoformat(),
        "method": "held_out_calibrated_fit_mass",
        "view_labels_used": False,
        "performance_labels_used": False,
        "minimum_rows": MINIMUM_ROWS,
        "categories": categories,
        "sources": {
            "held_out_probabilities": {
                "path": str(oof_path.relative_to(root)),
                "sha256": sha256_file(oof_path),
            },
            "taxonomy": {
                "path": "artifacts/v5/category-taxonomy.json",
                "sha256": taxonomy.sha256,
            },
            "training_rows": {
                "path": str(training_path.relative_to(root)),
                "sha256": sha256_file(training_path),
            },
        },
    }
    _write_json(output_path, payload)
    print(f"Saved {output_path.relative_to(root)}")
    for product, entry in categories.items():
        mark = "ok " if entry["supported"] else "SKIP"
        median = entry.get("quantiles", {}).get("50")
        print(
            f"  {mark} {product:<18} rows={entry['rows']:<6} "
            f"ch={entry['channels']:<4} median_fit={median}"
        )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FileNotFoundError, KeyError, TypeError, ValueError) as exc:
        print(str(exc))
        raise SystemExit(2) from exc
