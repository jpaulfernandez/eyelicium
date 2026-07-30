"""Verified category references for the V5 framework layer."""

from __future__ import annotations

import json
import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

from thumbnail_signal.v4.config import (
    load_yaml,
    resolve_project_path,
    sha256_file,
)

CATEGORY_ARTIFACT_SCHEMA = "thumbnail-signal-v5-category-reference-v1"


class V5ArtifactError(RuntimeError):
    """Raised when a V5 artifact cannot be verified."""


class UnsupportedCategory(ValueError):
    """Raised when a request does not name a configured V5 category."""


@dataclass(frozen=True)
class CategoryResolution:
    requested_category: str
    requested_label: str
    reference_category: str
    reference_label: str
    fallback_used: bool
    fallback_reason: str | None
    reference_rows: int
    reference_channels: int
    distributions: dict[str, list[float]]
    quantiles: dict[str, dict[str, float]]


def _slug(value: str) -> str:
    normalized = value.strip().lower().replace("&", " and ")
    return re.sub(r"[^a-z0-9]+", "_", normalized).strip("_")


def midrank_percentile(value: float, reference: Sequence[float]) -> float:
    values = np.asarray(reference, dtype=np.float64)
    values = values[np.isfinite(values)]
    if values.size == 0 or not math.isfinite(float(value)):
        raise ValueError("A finite value and non-empty finite reference are required.")
    ordered = np.sort(values)
    left = np.searchsorted(ordered, value, side="left")
    right = np.searchsorted(ordered, value, side="right")
    return float(100.0 * float(left + right) / (2.0 * len(ordered)))


class CategoryReference:
    """Load and verify the V5 manifest plus its frozen score distributions."""

    def __init__(
        self,
        *,
        config_path: str = "config/v5/framework.yaml",
        artifact_path: str | Path | None = None,
    ) -> None:
        self.config_path = config_path
        self.config = load_yaml(config_path)
        category_config = self.config.get("category_reference")
        if not isinstance(category_config, Mapping):
            raise V5ArtifactError("The V5 category-reference configuration is missing.")
        self.artifact_path = resolve_project_path(
            artifact_path or str(category_config["artifact"])
        )
        self.distribution_path = resolve_project_path(
            str(category_config["distribution_artifact"])
        )
        self.training_path = resolve_project_path(
            str(category_config["training_rows_artifact"])
        )
        self._artifact = self._load_object(self.artifact_path, "V5 category artifact")
        self._distributions = self._load_object(
            self.distribution_path, "category score distribution"
        )
        self._validate()
        self._alias_map = self._aliases()

    @staticmethod
    def _load_object(path: Path, label: str) -> dict[str, Any]:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise V5ArtifactError(f"The {label} could not be read.") from exc
        if not isinstance(payload, dict):
            raise V5ArtifactError(f"The {label} must contain an object.")
        return payload

    def _validate(self) -> None:
        if self._artifact.get("schema_version") != CATEGORY_ARTIFACT_SCHEMA:
            raise V5ArtifactError("The V5 category artifact schema is unsupported.")
        if str(self._artifact.get("version")) != str(self.config.get("version")):
            raise V5ArtifactError(
                "The V5 framework and category artifact versions do not match."
            )
        if self._artifact.get("view_labels_used") is not False:
            raise V5ArtifactError(
                "Framework category references must not use performance labels."
            )
        expected_config = str(self._artifact.get("framework_config_sha256") or "")
        if expected_config != sha256_file(self.config_path):
            raise V5ArtifactError(
                "The V5 framework configuration has drifted from its category artifact."
            )
        rubric_path = resolve_project_path(str(self.config["rubric"]["source_config"]))
        expected_rubric = str(self._artifact.get("rubric_config_sha256") or "")
        if expected_rubric != sha256_file(rubric_path):
            raise V5ArtifactError(
                "The V5 rubric configuration has drifted from its category artifact."
            )
        sources = self._artifact.get("sources")
        if not isinstance(sources, Mapping):
            raise V5ArtifactError("The V5 category artifact has no source hashes.")
        for key, path in (
            ("rubric", rubric_path),
            ("distribution", self.distribution_path),
            ("training_rows", self.training_path),
        ):
            entry = sources.get(key)
            if not isinstance(entry, Mapping) or entry.get("sha256") != sha256_file(
                path
            ):
                raise V5ArtifactError(
                    f"The V5 {key} source failed checksum verification."
                )
        if not isinstance(self._artifact.get("categories"), Mapping):
            raise V5ArtifactError("The V5 category artifact has no category metadata.")
        if not isinstance(self._distributions.get("niches"), Mapping):
            raise V5ArtifactError("The category score distribution has no niches.")

    def _aliases(self) -> dict[str, str]:
        configured = self.config.get("categories")
        if not isinstance(configured, Mapping):
            raise V5ArtifactError("The V5 category list is missing.")
        aliases: dict[str, str] = {}
        for key, raw in configured.items():
            if not isinstance(raw, Mapping):
                raise V5ArtifactError(f"Category {key} must contain a mapping.")
            for value in (
                str(key),
                str(raw.get("label") or ""),
                *raw.get("aliases", []),
            ):
                if value:
                    aliases[_slug(str(value))] = str(key)
        return aliases

    def normalize(self, value: str) -> str:
        category = self._alias_map.get(_slug(value))
        if category is None:
            labels = ", ".join(self.labels())
            raise UnsupportedCategory(
                f"Choose one of the supported categories: {labels}."
            )
        return category

    def labels(self) -> list[str]:
        categories = self.config["categories"]
        return [str(value["label"]) for value in categories.values()]

    def label(self, key: str) -> str:
        return str(self.config["categories"][key]["label"])

    def prompt_key(self, key: str) -> str:
        return str(self.config["categories"][key]["prompt_key"])

    def resolve(self, requested: str) -> CategoryResolution:
        key = self.normalize(requested)
        metadata = self._artifact["categories"].get(key)
        if not isinstance(metadata, Mapping):
            raise V5ArtifactError(f"The category artifact has no entry for {key}.")
        supported = bool(metadata.get("supported"))
        fallback_key = str(self.config["category_reference"]["fallback_category"])
        reference_key = key if supported or key == fallback_key else fallback_key
        reference_metadata = self._artifact["categories"].get(reference_key)
        if not isinstance(reference_metadata, Mapping):
            raise V5ArtifactError(
                f"The category artifact has no fallback entry for {reference_key}."
            )
        raw = self._distributions["niches"].get(reference_key)
        if not isinstance(raw, Mapping):
            raise V5ArtifactError(
                f"The score distribution has no entry for {reference_key}."
            )
        distributions = {
            str(name): [float(value) for value in values]
            for name, values in raw.items()
            if isinstance(values, list)
        }
        quantiles_raw = reference_metadata.get("quantiles")
        if not isinstance(quantiles_raw, Mapping):
            raise V5ArtifactError(
                f"The category artifact has no quantiles for {reference_key}."
            )
        quantiles = {
            str(name): {
                str(marker): float(value)
                for marker, value in markers.items()
                if isinstance(value, (int, float))
            }
            for name, markers in quantiles_raw.items()
            if isinstance(markers, Mapping)
        }
        fallback_used = reference_key != key
        return CategoryResolution(
            requested_category=key,
            requested_label=self.label(key),
            reference_category=reference_key,
            reference_label=self.label(reference_key),
            fallback_used=fallback_used,
            fallback_reason=(
                "The selected category does not yet meet the configured minimum "
                "row and channel counts, so the general thumbnail reference is used."
                if fallback_used
                else None
            ),
            reference_rows=int(reference_metadata.get("rows", 0)),
            reference_channels=int(reference_metadata.get("channels", 0)),
            distributions=distributions,
            quantiles=quantiles,
        )

    @property
    def artifact_version(self) -> str:
        return str(self._artifact["version"])

    @property
    def artifact_sha256(self) -> str:
        return sha256_file(self.artifact_path)

    @property
    def thumbnail_count(self) -> int:
        return int(self._artifact.get("thumbnail_count", 0))

    @property
    def category_count(self) -> int:
        return len(self.config["categories"])


@lru_cache(maxsize=1)
def category_reference() -> CategoryReference:
    return CategoryReference()
