"""Build a reproducible, identity-blinded thumbnail attention study set.

The deployed manifest contains only opaque stimulus IDs and local image paths.
The video/channel mapping is written under ``artifacts/`` and must not be
deployed with the Next.js application.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATASET = ROOT / "artifacts" / "data" / "training_set.json"
DEFAULT_THUMBNAILS = ROOT / "artifacts" / "thumbnails"
DEFAULT_MANIFEST = ROOT / "attention-study" / "src" / "data" / "study-manifest.json"
DEFAULT_PUBLIC_ROOT = ROOT / "attention-study" / "public" / "stimuli"
DEFAULT_SOURCE_MAP_ROOT = ROOT / "artifacts" / "study"

CATEGORY_CONTENT_LABELS = {
    "education": "educational videos",
    "entertainment": "entertainment videos",
    "travel_lifestyle": "travel and lifestyle videos",
    "food_cooking": "food and cooking videos",
    "music_podcasts": "music and podcast videos",
    "vlog": "vlogs",
    "tech": "technology videos",
    "finance_business": "finance and business videos",
    "fitness_health": "fitness and health videos",
    "gaming": "gaming videos",
    "news_politics": "news and politics videos",
    "beauty_fashion": "beauty and fashion videos",
    "general": "different types of YouTube content",
}

GENERAL_CATEGORY_SOURCES = {
    "education": ("education",),
    "entertainment": ("entertainment",),
    "gaming": ("gaming",),
    "technology": ("tech",),
    "news_politics": ("news_politics",),
    "music_podcasts": ("music_podcasts",),
    "food_cooking": ("food_cooking",),
    "fitness_health": ("fitness_health",),
    "finance_business": ("finance_business",),
    "lifestyle": ("travel_lifestyle", "vlog", "beauty_fashion"),
}

GENERAL_CATEGORY_LABELS = {
    "education": "Education",
    "entertainment": "Entertainment",
    "gaming": "Gaming",
    "technology": "Technology",
    "news_politics": "News and politics",
    "music_podcasts": "Music and podcasts",
    "food_cooking": "Food and cooking",
    "fitness_health": "Fitness and health",
    "finance_business": "Finance and business",
    "lifestyle": "Lifestyle and vlogs",
}


def stable_seed(value: str) -> int:
    return int.from_bytes(hashlib.sha256(value.encode("utf-8")).digest()[:8], "big")


def source_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_candidates(
    dataset_path: Path,
    thumbnail_dir: Path,
    category: str,
) -> list[dict[str, Any]]:
    rows = json.loads(dataset_path.read_text(encoding="utf-8"))
    candidates: list[dict[str, Any]] = []
    for row in rows:
        if row.get("category") != category:
            continue
        video_id = row.get("video_id")
        channel_id = row.get("channel_id")
        if not isinstance(video_id, str) or not isinstance(channel_id, str):
            continue
        source_path = thumbnail_dir / f"{video_id}.jpg"
        if not source_path.is_file():
            continue
        candidates.append({**row, "_source_path": source_path})
    return candidates


def load_general_candidates(
    dataset_path: Path,
    thumbnail_dir: Path,
) -> dict[str, list[dict[str, Any]]]:
    rows = json.loads(dataset_path.read_text(encoding="utf-8"))
    source_to_study_category = {
        source_category: study_category
        for study_category, source_categories in GENERAL_CATEGORY_SOURCES.items()
        for source_category in source_categories
    }
    candidates: dict[str, list[dict[str, Any]]] = {
        category: [] for category in GENERAL_CATEGORY_SOURCES
    }
    for row in rows:
        study_category = source_to_study_category.get(row.get("category"))
        if not study_category:
            continue
        video_id = row.get("video_id")
        channel_id = row.get("channel_id")
        if not isinstance(video_id, str) or not isinstance(channel_id, str):
            continue
        source_path = thumbnail_dir / f"{video_id}.jpg"
        if not source_path.is_file():
            continue
        candidates[study_category].append(
            {
                **row,
                "_source_path": source_path,
                "_study_category": study_category,
            }
        )
    return candidates


def balanced_sample(
    candidates: list[dict[str, Any]],
    count: int,
    rng: random.Random,
) -> list[dict[str, Any]]:
    by_channel: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in candidates:
        by_channel[row["channel_id"]].append(row)

    for rows in by_channel.values():
        rng.shuffle(rows)

    channel_ids = sorted(by_channel)
    rng.shuffle(channel_ids)
    selected: list[dict[str, Any]] = []
    seen_images: set[str] = set()
    round_index = 0

    while len(selected) < count:
        made_progress = False
        round_channels = channel_ids.copy()
        rng.shuffle(round_channels)
        for channel_id in round_channels:
            rows = by_channel[channel_id]
            while round_index < len(rows):
                row = rows[round_index]
                digest = source_digest(row["_source_path"])
                if digest not in seen_images:
                    selected.append({**row, "_source_digest": digest})
                    seen_images.add(digest)
                    made_progress = True
                    break
                rows.pop(round_index)
            if len(selected) == count:
                break
        if not made_progress:
            break
        round_index += 1

    if len(selected) != count:
        raise RuntimeError(
            f"Could only select {len(selected)} unique images from {len(candidates)} "
            f"eligible rows; requested {count}."
        )
    return selected


def assign_grids(
    rows: list[dict[str, Any]],
    grid_size: int,
    rng: random.Random,
) -> list[list[dict[str, Any]]]:
    if len(rows) % grid_size:
        raise ValueError("Stimulus count must be divisible by the grid size.")

    grid_count = len(rows) // grid_size
    for _attempt in range(500):
        shuffled = rows.copy()
        rng.shuffle(shuffled)
        grids: list[list[dict[str, Any]]] = [[] for _ in range(grid_count)]
        channels: list[set[str]] = [set() for _ in range(grid_count)]

        success = True
        for row in shuffled:
            eligible = [
                index
                for index, grid in enumerate(grids)
                if len(grid) < grid_size and row["channel_id"] not in channels[index]
            ]
            if not eligible:
                success = False
                break
            smallest = min(len(grids[index]) for index in eligible)
            eligible = [index for index in eligible if len(grids[index]) == smallest]
            target = rng.choice(eligible)
            grids[target].append(row)
            channels[target].add(row["channel_id"])

        if success and all(len(grid) == grid_size for grid in grids):
            for grid in grids:
                rng.shuffle(grid)
            return grids

    raise RuntimeError("Could not build channel-distinct grids after 500 attempts.")


def assign_general_grids(
    rows: list[dict[str, Any]],
    grid_size: int,
    rng: random.Random,
) -> list[list[dict[str, Any]]]:
    """Build grids whose two mobile halves each contain every broad category."""

    categories = list(GENERAL_CATEGORY_SOURCES)
    if grid_size != len(categories) * 2:
        raise ValueError(
            "General grids require two stimuli per broad category so each "
            "mobile half contains every category once."
        )
    if len(rows) % grid_size:
        raise ValueError("Stimulus count must be divisible by the grid size.")

    grid_count = len(rows) // grid_size
    rows_by_category = {
        category: [
            row for row in rows if row.get("_study_category") == category
        ]
        for category in categories
    }
    expected_per_category = grid_count * 2
    if any(
        len(category_rows) != expected_per_category
        for category_rows in rows_by_category.values()
    ):
        raise ValueError(
            f"General sampling requires {expected_per_category} stimuli in "
            "each broad category."
        )

    pairs_by_category: dict[str, list[list[dict[str, Any]]]] = {}
    for category, category_rows in rows_by_category.items():
        for _attempt in range(5000):
            remaining = rng.sample(category_rows, k=len(category_rows))
            pairs: list[list[dict[str, Any]]] = []
            while remaining:
                first = remaining.pop()
                eligible = [
                    index
                    for index, row in enumerate(remaining)
                    if row["channel_id"] != first["channel_id"]
                ]
                if not eligible:
                    break
                second = remaining.pop(rng.choice(eligible))
                pairs.append([first, second])
            if not remaining and len(pairs) == grid_count:
                rng.shuffle(pairs)
                pairs_by_category[category] = pairs
                break
        if category not in pairs_by_category:
            raise RuntimeError(
                f"Could not create channel-distinct pairs for {category}."
            )

    grids: list[list[dict[str, Any]]] = []
    for grid_index in range(grid_count):
        variant_a: list[dict[str, Any]] = []
        variant_b: list[dict[str, Any]] = []
        for category in categories:
            pair = pairs_by_category[category][grid_index]
            rng.shuffle(pair)
            variant_a.append(pair[0])
            variant_b.append(pair[1])
        rng.shuffle(variant_a)
        rng.shuffle(variant_b)
        grids.append(variant_a + variant_b)
    return grids


def build_balanced_packs(
    grid_ids: list[str],
    trials_per_participant: int,
) -> list[dict[str, Any]]:
    """Create five packs with equal exposure for every fixed grid.

    With 25 grids, five-round packs cover each grid once across the five packs.
    Ten-round packs use overlapping cyclic windows so every grid appears twice.
    """

    if len(grid_ids) % 5:
        raise ValueError("Balanced packs require a grid count divisible by five.")
    stride = len(grid_ids) // 5
    if trials_per_participant not in {stride, stride * 2}:
        raise ValueError(
            "Trials per participant must be one or two fifths of the grid count."
        )

    packs = []
    for index in range(5):
        start = index * stride
        packs.append(
            {
                "id": f"p{index + 1:02d}",
                "gridIds": [
                    grid_ids[(start + offset) % len(grid_ids)]
                    for offset in range(trials_per_participant)
                ],
            }
        )

    exposure_counts = Counter(
        grid_id for pack in packs for grid_id in pack["gridIds"]
    )
    if set(exposure_counts) != set(grid_ids) or len(set(exposure_counts.values())) != 1:
        raise RuntimeError("Pack construction did not balance grid exposure.")
    return packs


def write_webp(source: Path, destination: Path, width: int, height: int) -> None:
    with Image.open(source) as image:
        image = ImageOps.exif_transpose(image).convert("RGB")
        image = ImageOps.fit(
            image,
            (width, height),
            method=Image.Resampling.LANCZOS,
            centering=(0.5, 0.5),
        )
        image.save(
            destination,
            "WEBP",
            quality=78,
            method=6,
            exact=True,
        )


def build(args: argparse.Namespace) -> None:
    dataset_path = Path(args.dataset).resolve()
    thumbnail_dir = Path(args.thumbnails).resolve()
    manifest_path = Path(args.manifest).resolve()
    public_dir = (
        Path(args.public_dir).resolve()
        if args.public_dir
        else DEFAULT_PUBLIC_ROOT / args.study_version
    )
    source_map_path = (
        Path(args.source_map).resolve()
        if args.source_map
        else DEFAULT_SOURCE_MAP_ROOT / f"{args.study_version}-source-map.json"
    )

    if (
        args.count <= 0
        or args.grid_size <= 1
        or args.target_judgments_per_stimulus <= 0
    ):
        raise ValueError("Count, grid size, and target judgments must be positive.")
    if args.count % args.grid_size:
        raise ValueError("--count must be divisible by --grid-size.")
    if args.grid_size % 2:
        raise ValueError("--grid-size must be even to create mobile variants.")
    if (
        (args.count // args.grid_size) * args.target_judgments_per_stimulus
    ) % args.trials_per_participant:
        raise ValueError(
            "The exposure target must produce a whole-number participant count."
        )

    rng = random.Random(stable_seed(args.seed))
    if args.category == "general":
        category_count = len(GENERAL_CATEGORY_SOURCES)
        if args.count % category_count:
            raise ValueError(
                f"General stimulus count must be divisible by {category_count}."
            )
        count_per_category = args.count // category_count
        candidates_by_category = load_general_candidates(
            dataset_path,
            thumbnail_dir,
        )
        selected = []
        for category, candidates in candidates_by_category.items():
            category_rng = random.Random(
                stable_seed(f"{args.seed}:{category}")
            )
            category_rows = balanced_sample(
                candidates,
                count_per_category,
                category_rng,
            )
            for row in category_rows:
                row["_study_category"] = category
            selected.extend(category_rows)
        rng.shuffle(selected)
    else:
        candidates = load_candidates(dataset_path, thumbnail_dir, args.category)
        selected = balanced_sample(candidates, args.count, rng)
        for row in selected:
            row["_study_category"] = args.category

    for index, row in enumerate(selected, start=1):
        row["_stimulus_id"] = f"s{index:04d}"
        row["_public_name"] = f"stimulus-{index:04d}.webp"

    grids = (
        assign_general_grids(selected, args.grid_size, rng)
        if args.category == "general"
        else assign_grids(selected, args.grid_size, rng)
    )
    grid_ids = [f"g{index:02d}" for index in range(1, len(grids) + 1)]
    packs = build_balanced_packs(grid_ids, args.trials_per_participant)
    mobile_grid_size = args.grid_size // 2
    desktop_participants = (
        len(grids) * args.target_judgments_per_stimulus
    ) // args.trials_per_participant
    mobile_participants = (
        len(grids) * 2 * args.target_judgments_per_stimulus
    ) // args.trials_per_participant

    public_dir.mkdir(parents=True, exist_ok=True)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    source_map_path.parent.mkdir(parents=True, exist_ok=True)

    expected_names = {row["_public_name"] for row in selected}
    for stale_path in public_dir.glob("stimulus-*.webp"):
        if stale_path.name not in expected_names:
            stale_path.unlink()

    for row in selected:
        write_webp(
            row["_source_path"],
            public_dir / row["_public_name"],
            args.width,
            args.height,
        )

    public_prefix = f"/stimuli/{args.study_version}"
    manifest_grids = []
    for index, grid in enumerate(grids, start=1):
        stimulus_ids = [row["_stimulus_id"] for row in grid]
        manifest_grids.append(
            {
                "id": f"g{index:02d}",
                "stimulusIds": stimulus_ids,
                "mobileVariants": {
                    "a": stimulus_ids[:mobile_grid_size],
                    "b": stimulus_ids[mobile_grid_size:],
                },
            }
        )

    schema_version = 4 if args.category == "general" else 3
    manifest = {
        "schemaVersion": schema_version,
        "studyVersion": args.study_version,
        "category": args.category,
        "populationLabel": (
            "YouTube thumbnails"
            if args.category == "general"
            else f"{args.category.replace('_', ' ').title()} thumbnails"
        ),
        "contentLabel": CATEGORY_CONTENT_LABELS.get(
            args.category,
            f"{args.category.replace('_', ' ')} videos",
        ),
        "categories": [
            {
                "id": category,
                "label": GENERAL_CATEGORY_LABELS[category],
            }
            for category in GENERAL_CATEGORY_SOURCES
        ]
        if args.category == "general"
        else [
            {
                "id": args.category,
                "label": args.category.replace("_", " ").title(),
            }
        ],
        "gridSize": args.grid_size,
        "gridCount": len(grids),
        "trialsPerParticipant": args.trials_per_participant,
        "targetJudgmentsPerStimulus": args.target_judgments_per_stimulus,
        "protocols": {
            "desktop20": {
                "choiceSetSize": args.grid_size,
                "recommendedParticipants": desktop_participants,
                "variants": ["all"],
            },
            "mobile10": {
                "choiceSetSize": mobile_grid_size,
                "recommendedParticipants": mobile_participants,
                "variants": ["a", "b"],
            },
        },
        "stimuli": [
            {
                "id": row["_stimulus_id"],
                "src": f"{public_prefix}/{row['_public_name']}",
                "category": row["_study_category"],
            }
            for row in selected
        ],
        "grids": manifest_grids,
        "packs": packs,
    }

    source_map = {
        "schemaVersion": schema_version,
        "studyVersion": args.study_version,
        "seed": args.seed,
        "category": args.category,
        "selection": {
            "strategy": (
                "broad-category and channel-balanced mobile halves"
                if args.category == "general"
                else "channel-balanced round robin"
            ),
            "stimulusCount": len(selected),
            "gridSize": args.grid_size,
            "gridCount": len(grids),
            "trialsPerParticipant": args.trials_per_participant,
            "packCount": len(packs),
            "targetJudgmentsPerStimulus": args.target_judgments_per_stimulus,
            "protocols": manifest["protocols"],
            "uniqueChannels": len({row["channel_id"] for row in selected}),
            "maximumStimuliPerChannel": max(
                Counter(row["channel_id"] for row in selected).values()
            ),
            "stimuliByCategory": dict(
                sorted(
                    Counter(
                        row["_study_category"] for row in selected
                    ).items()
                )
            ),
        },
        "stimuli": [
            {
                "stimulusId": row["_stimulus_id"],
                "videoId": row["video_id"],
                "channelId": row["channel_id"],
                "channelKey": hashlib.sha256(
                    row["channel_id"].encode("utf-8")
                ).hexdigest()[:16],
                "title": row.get("title"),
                "publishedAt": row.get("published_at"),
                "sourceCategory": row.get("category"),
                "studyCategory": row["_study_category"],
                "sourceSha256": row["_source_digest"],
                "sourcePath": str(row["_source_path"].relative_to(ROOT)),
                "publicPath": f"{public_prefix}/{row['_public_name']}",
            }
            for row in selected
        ],
        "grids": manifest["grids"],
        "packs": packs,
    }

    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    source_map_path.write_text(
        json.dumps(source_map, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    print(
        f"Built {len(selected)} stimuli in {len(grids)} grids and "
        f"{len(packs)} balanced packs at "
        f"{public_dir.relative_to(ROOT)}"
    )
    print(f"Public manifest: {manifest_path.relative_to(ROOT)}")
    print(f"Private source map: {source_map_path.relative_to(ROOT)}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", default=DEFAULT_DATASET)
    parser.add_argument("--thumbnails", default=DEFAULT_THUMBNAILS)
    parser.add_argument("--manifest", default=DEFAULT_MANIFEST)
    parser.add_argument("--public-dir")
    parser.add_argument("--source-map")
    parser.add_argument("--study-version", default="first-look-education-v2")
    parser.add_argument("--category", default="education")
    parser.add_argument("--count", type=int, default=500)
    parser.add_argument("--grid-size", type=int, default=20)
    parser.add_argument("--width", type=int, default=384)
    parser.add_argument("--height", type=int, default=216)
    parser.add_argument("--trials-per-participant", type=int, choices=[5, 10], default=10)
    parser.add_argument("--target-judgments-per-stimulus", type=int, default=20)
    parser.add_argument("--seed", default="first-look-pilot-v1")
    return parser.parse_args()


if __name__ == "__main__":
    build(parse_args())
