"""Load and checksum the immutable v4 experiment configuration."""

from __future__ import annotations

import hashlib
import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml


def project_root() -> Path:
    override = os.environ.get("THUMBNAIL_SIGNAL_ROOT")
    if override:
        return Path(override).expanduser().resolve()
    return Path(__file__).resolve().parents[3]


def resolve_project_path(path: str | Path) -> Path:
    value = Path(path)
    return value if value.is_absolute() else project_root() / value


@lru_cache(maxsize=8)
def load_yaml(relative_path: str) -> dict[str, Any]:
    path = resolve_project_path(relative_path)
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise TypeError(f"{relative_path} must contain a mapping")
    return payload


@lru_cache(maxsize=8)
def load_json(relative_path: str) -> dict[str, Any]:
    path = resolve_project_path(relative_path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise TypeError(f"{relative_path} must contain an object")
    return payload


def sha256_file(path: str | Path) -> str:
    resolved = resolve_project_path(path)
    digest = hashlib.sha256()
    with resolved.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def v4_config_evidence() -> dict[str, Any]:
    files = [
        "config/v4/rubric.yaml",
        "config/v4/hook-prompts.yaml",
        "config/v4/empirical.yaml",
        "artifacts/v4/release.json",
    ]
    return {
        "specification": "thumbnail-signal-spec-v4.md",
        "version": str(load_yaml("config/v4/empirical.yaml")["version"]),
        "config_hashes": {path: sha256_file(path) for path in files},
        "image_retained": False,
    }
