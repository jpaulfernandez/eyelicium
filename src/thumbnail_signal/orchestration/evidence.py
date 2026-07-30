"""Evidence logger for stage runs."""

import os
import json
from datetime import datetime, timezone

EVIDENCE_DIR = "artifacts/reports/runs"

def save_evidence(stage_name: str, data: dict):
    os.makedirs(EVIDENCE_DIR, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    filepath = os.path.join(EVIDENCE_DIR, f"{ts}_{stage_name}.json")
    with open(filepath, "w") as f:
        json.dump(data, f, indent=2)
    return filepath
