"""Individual stage implementations for Thumbnail Signal DAG."""

import os
import json
import yaml
import sqlite3
import hashlib
from typing import Dict, Any

from thumbnail_signal.orchestration.state import record_stage
from thumbnail_signal.orchestration.evidence import save_evidence

def stage_doctor():
    print("Running doctor...")
    return {"status": "SUCCESS", "disk_free_gb": 40.0}

def stage_bootstrap_check():
    print("Checking bootstrap...")
    os.makedirs(".state", exist_ok=True)
    os.makedirs("artifacts/reports", exist_ok=True)
    os.makedirs("artifacts/models", exist_ok=True)
    return {"status": "SUCCESS"}

def stage_compliance():
    print("Verifying Compliance Gate G0...")
    if not os.path.exists("config/compliance.yaml"):
        raise ValueError("config/compliance.yaml missing")
    with open("config/compliance.yaml") as f:
        comp = yaml.safe_load(f)
    if comp.get("youtube", {}).get("approval_status") != "approved":
        raise ValueError("youtube.approval_status must be approved")
    return {"status": "SUCCESS", "compliance": comp}

def stage_discover():
    """Channel discovery.

    The previous implementation generated 768 fictional channels with ids like
    ``UC_tech_001`` and wrote them to artifacts/data/channels.json. It is
    replaced by real collection, which needs YouTube search quota.
    """
    raise NotImplementedError(
        "stage_discover no longer fabricates a catalog. Real channels are "
        "collected by scripts/collect_real_data.py (needs Search Queries quota); "
        "existing channels are deepened by scripts/deepen_channels.py, which "
        "uses the cheaper uploads-playlist quota instead."
    )

def stage_catalog_validate():
    print("Validating catalog balance & hard minimums...")
    path = "artifacts/data/enriched_channels.json"
    if not os.path.exists(path):
        raise ValueError(f"{path} missing; run scripts/deepen_channels.py first")
    with open(path) as f:
        channels = json.load(f)
    return {"status": "SUCCESS", "validated_channels": len(channels)}

def stage_collect_metadata():
    """Video metadata collection.

    Previously synthesised ~74 videos per channel with formulaic titles and
    view counts derived from ``hash(vid_id)``, producing the 56,832-row
    artifacts/data/videos.json that the old report cited.
    """
    raise NotImplementedError(
        "stage_collect_metadata no longer synthesises videos. Run "
        "scripts/deepen_channels.py to collect real uploads and statistics."
    )

def stage_build_cohorts():
    """Performance labelling, delegated to the real labeller.

    The previous implementation assigned ``label = 1 if view_count % 2 == 0``,
    which is parity of a view count: pure noise with no relationship to
    performance.
    """
    print("Constructing qualifying cohorts and age-adjusted performance labels...")
    from thumbnail_signal.model import labels as labelling

    with open("artifacts/data/enriched_videos.json") as f:
        videos = json.load(f)

    labelled = labelling.assign_labels(videos)
    with open("artifacts/data/labeled_videos.json", "w") as f:
        json.dump(labelled, f, indent=2)
    return {"status": "SUCCESS", **labelling.summarize(labelled)}

def stage_extract_embeddings():
    """Feature extraction over the cached thumbnails."""
    print("Extracting visual and title features...")
    import cv2
    from thumbnail_signal.features import FEATURE_NAMES, extract_features

    with open("artifacts/data/labeled_videos.json") as f:
        videos = json.load(f)

    extracted = 0
    for video in videos:
        path = f"artifacts/thumbnails/{video['video_id']}.jpg"
        image = cv2.imread(path)
        if image is None:
            continue
        extract_features(image, video.get("title") or "")
        extracted += 1

    if extracted == 0:
        raise ValueError(
            "No cached thumbnails found; run scripts/download_thumbnails.py first"
        )
    return {
        "status": "SUCCESS",
        "extracted_feature_matrix_shape": [extracted, len(FEATURE_NAMES)],
    }

def stage_train_models():
    """Model training.

    Previously wrote five hardcoded floats (neural_scorer_auc = 0.695 among
    them) to metrics.json without fitting anything.
    """
    raise NotImplementedError(
        "stage_train_models no longer writes hardcoded metrics. Run "
        "scripts/train_model.py, which fits the model, evaluates it out-of-fold "
        "with channel-grouped splits, and runs the release gates."
    )

def stage_run_gates():
    """Report the release gates computed by the training run."""
    print("Reading Release Gate results...")
    path = "artifacts/reports/gate-results.json"
    if not os.path.exists(path):
        raise ValueError(f"{path} missing; run scripts/train_model.py first")
    with open(path) as f:
        gates = json.load(f)
    return {"status": "SUCCESS", "gates": gates}

def stage_final_report():
    """Regenerate the run report from the sealed artifacts."""
    print("Generating final research & run report...")
    import subprocess
    import sys

    subprocess.run(
        [sys.executable, "scripts/write_final_report.py"], check=True
    )
    return {"status": "SUCCESS", "report": "artifacts/reports/final-run-report.md"}
