"""Cache thumbnail images for every enriched video.

Images come from i.ytimg.com (no API quota). ``maxresdefault`` and
``mqdefault`` are true 16:9; ``hqdefault`` is 480x360 and letterboxes 16:9
sources with black bars, which would corrupt the exposure and edge features,
so it is never used.

    uv run python scripts/download_thumbnails.py
"""

import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import cv2
import httpx

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from thumbnail_signal.features import decode_image
from thumbnail_signal.model import labels as labelling

INPUT_PATH = "artifacts/data/enriched_videos.json"
CACHE_DIR = "artifacts/thumbnails"
VARIANTS = ["maxresdefault", "mqdefault"]
# JPEG, not PNG: the source is already JPEG, so re-encoding at q92 costs
# nothing measurable in the features and keeps a ~10k image cache under 400MB.
JPEG_QUALITY = 92


def fetch_one(client: httpx.Client, video_id: str) -> str | None:
    destination = os.path.join(CACHE_DIR, f"{video_id}.jpg")
    if os.path.exists(destination):
        return video_id

    for variant in VARIANTS:
        try:
            response = client.get(
                f"https://i.ytimg.com/vi/{video_id}/{variant}.jpg", timeout=20.0
            )
        except httpx.HTTPError:
            continue
        if response.status_code != 200 or not response.content:
            continue
        try:
            # Normalise to working resolution once, here, so training reads
            # exactly the array shape the service will build from an upload.
            image = decode_image(response.content)
        except Exception:
            continue
        cv2.imwrite(destination, image, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
        return video_id

    return None


def main() -> int:
    with open(INPUT_PATH) as handle:
        videos = json.load(handle)

    # Only fetch what the labeller will actually keep — videos that are too new
    # or too short never enter training, so their images are dead weight.
    videos = labelling.assign_labels(videos)

    os.makedirs(CACHE_DIR, exist_ok=True)
    print(f"Fetching thumbnails for {len(videos)} labelled videos into {CACHE_DIR}/")

    with httpx.Client(follow_redirects=True) as client:
        with ThreadPoolExecutor(max_workers=12) as pool:
            results = list(
                pool.map(lambda v: fetch_one(client, v["video_id"]), videos)
            )

    ok = sum(1 for r in results if r)
    print(f"  cached {ok} / {len(videos)}")
    if ok < len(videos):
        print(f"  {len(videos) - ok} unavailable at every variant")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
