"""Seal the fixed V5 review and its separate experimental model layer."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "artifacts/v5/implementation-manifest.json"

IMPLEMENTATION_FILES = (
    "v5.md",
    "README.md",
    "DEPLOY.md",
    "PRODUCT.md",
    "DESIGN.md",
    "pyproject.toml",
    "uv.lock",
    "modal_app.py",
    "config/v5/framework.yaml",
    "config/v5/rubric.yaml",
    "config/v5/multitask.yaml",
    "config/v5/multitask-runtime.yaml",
    "artifacts/v5/category-rubric-reference.json",
    "artifacts/v5/category-reference.json",
    "artifacts/v5/category-taxonomy.json",
    "artifacts/v5/category-fit-reference.json",
    "artifacts/v5/multitask-evaluation.json",
    "artifacts/v5/multitask-model.pt",
    "artifacts/v5/multitask-preprocessor.joblib",
    "artifacts/v5/convention-gap.joblib",
    "artifacts/attention/first-look-general-v1.json",
    "src/thumbnail_signal/attention/__init__.py",
    "src/thumbnail_signal/attention/model.py",
    "src/thumbnail_signal/features/structural.py",
    "src/thumbnail_signal/v4/geometry.py",
    "src/thumbnail_signal/v4/rubric.py",
    "src/thumbnail_signal/v4/semantics.py",
    "src/thumbnail_signal/v5/__init__.py",
    "src/thumbnail_signal/v5/category.py",
    "src/thumbnail_signal/v5/multitask.py",
    "src/thumbnail_signal/v5/runtime.py",
    "src/thumbnail_signal/v5/taxonomy.py",
    "src/thumbnail_signal/service/main.py",
    "src/thumbnail_signal/service/schemas.py",
    "src/thumbnail_signal/service/v5.py",
    "src/thumbnail_signal/service/v5_channel.py",
    "scripts/build_v5_rubric_reference.py",
    "scripts/build_v5_category_reference.py",
    "scripts/build_v5_category_taxonomy.py",
    "scripts/build_v5_fit_reference.py",
    "scripts/run_v5_multitask_experiment.py",
    "scripts/train_attention_model.py",
    "scripts/prepare_v5_runtime.py",
    "scripts/package_v5_evidence.py",
    "web/src/lib/api.ts",
    "web/src/lib/attentionStudy.ts",
    "web/src/lib/v5.ts",
    "web/src/lib/v5Artifacts.ts",
    "web/src/app/page.tsx",
    "web/src/app/HomeClient.tsx",
    "web/src/app/findings/page.tsx",
    "web/src/app/methodology/page.tsx",
    "web/src/app/layout.tsx",
    "web/src/app/score/page.tsx",
    "web/src/app/score/ScoreClient.tsx",
    "web/src/app/report/page.tsx",
    "web/src/app/report/ReportClient.tsx",
    "web/src/app/report/ReportContext.tsx",
    "web/src/app/ThisOrThatClient.tsx",
    "web/src/app/how-we-score/page.tsx",
    "web/src/components/AnnotatedThumbnail.tsx",
    "web/src/components/Footer.tsx",
    "web/src/components/ImageInput.tsx",
    "web/src/components/Nav.tsx",
    "web/src/components/attention/AttentionReadiness.tsx",
    "web/src/components/v5/CategoryRangeDemo.tsx",
    "web/src/components/v5/FrameworkProfile.tsx",
    "web/src/components/v5/ExperimentalModelCheck.tsx",
    "web/src/components/v5/ScoreResult.tsx",
    "web/src/components/v5/TypicalityTrack.tsx",
    "web/src/components/v5/ConventionGap.tsx",
    "web/src/components/v5/CheckDotPlot.tsx",
    "web/src/components/v5/TechnicalPanel.tsx",
    "web/src/components/v5/ChannelStrip.tsx",
    "web/src/app/globals.css",
    "tests/test_v5_contracts.py",
    "tests/test_v5_multitask.py",
    "tests/test_v5_runtime.py",
    "tests/test_v5_channel.py",
    "tests/test_attention_model.py",
    "tests/test_service_stability.py",
    "web/tests/e2e/fixtures.ts",
    "web/tests/e2e/v4-product.spec.ts",
    "docs/implementation_status.yaml",
    "docs/model-training-and-comparison.md",
    "docs/v5-implementation-report.md",
    "docs/v5-multitask-experiment.md",
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise TypeError(f"{path.relative_to(ROOT)} must contain a JSON object")
    return payload


def read_yaml(path: Path) -> dict[str, Any]:
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise TypeError(f"{path.relative_to(ROOT)} must contain a mapping")
    return payload


def validate_framework() -> dict[str, Any]:
    framework_path = ROOT / "config/v5/framework.yaml"
    rubric_path = ROOT / "config/v5/rubric.yaml"
    framework = read_yaml(framework_path)
    rubric = read_yaml(rubric_path)
    execution = framework.get("execution", {})
    if framework.get("version") != "5.0.0" or framework.get("status") != "ACTIVE":
        raise ValueError("The V5 framework must be version 5.0.0 and ACTIVE")
    if rubric.get("version") != "5.0.0":
        raise ValueError("The active V5 rubric must be version 5.0.0")
    prohibited_true = (
        "category_weights_learned",
        "supervised_regression_used",
        "supervised_classification_used",
        "performance_targets_used",
        "performance_prediction_available",
    )
    if any(execution.get(key) is not False for key in prohibited_true):
        raise ValueError("The V5 execution contract contains a predictive capability")
    weights = [
        float(criterion["weight"]) for criterion in rubric.get("criteria", {}).values()
    ]
    if abs(sum(weights) - 1.0) > 1e-9:
        raise ValueError("The V5 rubric weights must sum to one")
    return framework


def validate_references(framework: dict[str, Any]) -> dict[str, Any]:
    category_path = ROOT / str(framework["category_reference"]["artifact"])
    distribution_path = ROOT / str(
        framework["category_reference"]["distribution_artifact"]
    )
    category = read_json(category_path)
    distribution = read_json(distribution_path)
    if category.get("schema_version") != "thumbnail-signal-v5-category-reference-v1":
        raise ValueError("Unsupported V5 category-reference schema")
    if (
        category.get("view_labels_used") is not False
        or distribution.get("view_labels_used") is not False
        or distribution.get("performance_labels_used") is not False
    ):
        raise ValueError("Active V5 references must be label-free")
    if category.get("framework_config_sha256") != sha256(
        ROOT / "config/v5/framework.yaml"
    ):
        raise ValueError("The category reference does not match the framework")
    if category.get("rubric_config_sha256") != sha256(ROOT / "config/v5/rubric.yaml"):
        raise ValueError("The category reference does not match the rubric")
    return category


def validate_experimental_layer() -> None:
    runtime = read_yaml(ROOT / "config/v5/multitask-runtime.yaml")
    if runtime.get("enabled") is not True:
        raise ValueError("The V5.1 experimental runtime must be enabled")
    if runtime.get("regression", {}).get("decision_grade") is not False:
        raise ValueError("The V5.1 regression must remain non-decision-grade")
    for name in ("evaluation", "model", "preprocessor"):
        artifact = runtime.get("artifacts", {}).get(name, {})
        path = ROOT / str(artifact.get("path") or "")
        if not path.is_file():
            raise FileNotFoundError(f"Missing V5.1 {name} artifact")
        if artifact.get("sha256") != sha256(path):
            raise ValueError(f"The V5.1 {name} artifact failed its integrity check")
    evaluation = read_json(ROOT / str(runtime["artifacts"]["evaluation"]["path"]))
    if evaluation.get("status") != "EVALUATED":
        raise ValueError("The V5.1 experiment must have completed evaluation")


def main() -> None:
    framework = validate_framework()
    category = validate_references(framework)
    validate_experimental_layer()

    files: list[dict[str, Any]] = []
    for relative in IMPLEMENTATION_FILES:
        path = ROOT / relative
        if not path.is_file():
            raise FileNotFoundError(f"Missing required V5 file: {relative}")
        files.append(
            {
                "path": relative,
                "sha256": sha256(path),
                "bytes": path.stat().st_size,
            }
        )

    manifest = {
        "schema_version": "thumbnail-signal-v5-framework-manifest-v3",
        "version": "5.0.0",
        "status": "ACTIVE",
        "generated_at": datetime.now(UTC).isoformat(),
        "product_mode": (
            "research_backed_category_review_with_human_attention_preview"
        ),
        "performance_prediction_enabled": False,
        "supervised_regression_used": False,
        "supervised_classification_used": False,
        "experimental_model_connected": True,
        "experimental_supervised_regression_exposed": True,
        "experimental_supervised_classification_exposed": True,
        "experimental_regression_decision_grade": False,
        "attention_model_connected": True,
        "attention_model_status": "research_preview",
        "attention_performance_labels_used": False,
        "attention_quality_weights_affected": False,
        "reference_thumbnails": int(category.get("thumbnail_count", 0)),
        "category_count": len(category.get("categories", {})),
        "files": files,
    }

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    temporary = OUTPUT.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, OUTPUT)
    print(f"Wrote {OUTPUT.relative_to(ROOT)} with {len(files)} verified files.")


if __name__ == "__main__":
    main()
