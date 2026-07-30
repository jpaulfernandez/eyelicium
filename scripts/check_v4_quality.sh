#!/usr/bin/env bash
set -euo pipefail

task_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$task_root"

v4_lint_scope=(
  src/thumbnail_signal/v4
  src/thumbnail_signal/service/main.py
  src/thumbnail_signal/service/schemas.py
  src/thumbnail_signal/service/v2.py
  src/thumbnail_signal/service/channel_v4.py
  src/thumbnail_signal/service/predict.py
  scripts/build_v4_semantic_reference.py
  scripts/build_v4_ocr_reference.py
  scripts/build_v4_niche_reference.py
  scripts/run_v4_experiment.py
  scripts/package_v4_inference_bundle.py
  tests/test_v4_rubric.py
  tests/test_v4_geometry_and_labels.py
  tests/test_v4_evaluation.py
  tests/test_v2_contracts.py
)

v4_type_scope=(
  src/thumbnail_signal/v4
  src/thumbnail_signal/service/main.py
  src/thumbnail_signal/service/schemas.py
  src/thumbnail_signal/service/v2.py
  src/thumbnail_signal/service/channel_v4.py
  src/thumbnail_signal/service/predict.py
  scripts/build_v4_semantic_reference.py
  scripts/build_v4_ocr_reference.py
  scripts/build_v4_niche_reference.py
  scripts/run_v4_experiment.py
  scripts/package_v4_inference_bundle.py
)

uv run ruff check "${v4_lint_scope[@]}"
uv run ruff format --check "${v4_lint_scope[@]}"
uv run mypy "${v4_type_scope[@]}"
uv run pytest -q
