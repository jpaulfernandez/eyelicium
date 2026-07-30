"""Product-category to official-category mixture, derived from measured data.

The classifier emits official YouTube categories. Creators pick a product
category. The two vocabularies do not correspond one to one, so the bridge is
an empirical mixture measured per product category and sealed in
``artifacts/v5/category-taxonomy.json``.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

from thumbnail_signal.v4.config import resolve_project_path, sha256_file

TAXONOMY_SCHEMA = "thumbnail-signal-v5-category-taxonomy-v1"
TAXONOMY_ARTIFACT = "artifacts/v5/category-taxonomy.json"


class TaxonomyUnavailable(RuntimeError):
    """Raised when the category taxonomy artifact cannot be used safely."""


@dataclass(frozen=True)
class CategoryMixture:
    category: str
    label: str
    supported: bool
    unsupported_reason: str | None
    rows: int
    channels: int
    weights: dict[str, float]
    labels: dict[str, str]
    primary_official_category: str | None

    @property
    def primary_label(self) -> str | None:
        if self.primary_official_category is None:
            return None
        return self.labels.get(
            self.primary_official_category,
            self.primary_official_category,
        )

    def top(self, count: int = 3) -> list[tuple[str, str, float]]:
        ordered = sorted(self.weights.items(), key=lambda item: -item[1])
        return [
            (official, self.labels.get(official, official), weight)
            for official, weight in ordered[:count]
        ]


class CategoryTaxonomy:
    """Load and verify the sealed product-to-official category mixture."""

    def __init__(self, artifact_path: str | Path = TAXONOMY_ARTIFACT) -> None:
        self.path = resolve_project_path(artifact_path)
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise TaxonomyUnavailable(
                "The category taxonomy artifact could not be read."
            ) from exc
        if not isinstance(payload, Mapping):
            raise TaxonomyUnavailable("The category taxonomy must contain an object.")
        if payload.get("schema_version") != TAXONOMY_SCHEMA:
            raise TaxonomyUnavailable("The category taxonomy schema is unsupported.")
        if payload.get("view_labels_used") is not False:
            raise TaxonomyUnavailable("The category taxonomy must be label-free.")
        categories = payload.get("categories")
        if not isinstance(categories, Mapping) or not categories:
            raise TaxonomyUnavailable("The category taxonomy has no categories.")
        self._payload = dict(payload)
        self._categories = dict(categories)
        self.order = [str(value) for value in payload["modelled_official_categories"]]

    @property
    def version(self) -> str:
        return str(self._payload.get("version", ""))

    @property
    def sha256(self) -> str:
        return sha256_file(self.path)

    def mixture(self, category: str) -> CategoryMixture:
        entry = self._categories.get(str(category))
        if not isinstance(entry, Mapping):
            raise TaxonomyUnavailable(
                f"The category taxonomy has no entry for {category}."
            )
        weights = {
            str(key): float(value)
            for key, value in dict(entry.get("mixture", {})).items()
        }
        return CategoryMixture(
            category=str(category),
            label=str(entry.get("label", category)),
            supported=bool(entry.get("supported")),
            unsupported_reason=(
                str(entry["unsupported_reason"])
                if entry.get("unsupported_reason")
                else None
            ),
            rows=int(entry.get("rows", 0)),
            channels=int(entry.get("channels", 0)),
            weights=weights,
            labels={
                str(key): str(value)
                for key, value in dict(entry.get("mixture_labels", {})).items()
            },
            primary_official_category=(
                str(entry["primary_official_category"])
                if entry.get("primary_official_category")
                else None
            ),
        )

    def fit_mass(
        self,
        probabilities: Sequence[float] | np.ndarray,
        category: str,
        *,
        order: Sequence[str] | None = None,
    ) -> float:
        """Expected model probability under a category's own measured mixture.

        This is deliberately not "probability the creator chose correctly". It
        is how much of the model's read falls on the official categories that
        this product category actually uses.
        """
        values = np.asarray(probabilities, dtype=np.float64).ravel()
        keys = [str(value) for value in (order if order is not None else self.order)]
        if len(values) != len(keys):
            raise TaxonomyUnavailable(
                "Class probabilities do not align with the taxonomy order."
            )
        if not np.isfinite(values).all() or np.any(values < 0):
            raise TaxonomyUnavailable("Class probabilities must be finite and positive.")
        weights = self.mixture(category).weights
        return float(
            sum(values[index] * weights.get(key, 0.0) for index, key in enumerate(keys))
        )

    def evidence(self) -> dict[str, Any]:
        return {
            "artifact": str(self.path.name),
            "sha256": self.sha256,
            "version": self.version,
            "method": str(self._payload.get("method", "")),
            "minimum_rows": int(self._payload.get("minimum_rows", 0)),
            "minimum_channels": int(self._payload.get("minimum_channels", 0)),
        }


FIT_SCHEMA = "thumbnail-signal-v5-fit-reference-v1"
FIT_ARTIFACT = "artifacts/v5/category-fit-reference.json"


class FitReference:
    """Held-out fit-mass distributions, so a raw mass can become a count."""

    def __init__(self, artifact_path: str | Path = FIT_ARTIFACT) -> None:
        self.path = resolve_project_path(artifact_path)
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise TaxonomyUnavailable(
                "The category fit reference could not be read."
            ) from exc
        if payload.get("schema_version") != FIT_SCHEMA:
            raise TaxonomyUnavailable("The category fit reference schema is unsupported.")
        if payload.get("view_labels_used") is not False:
            raise TaxonomyUnavailable("The category fit reference must be label-free.")
        self._payload = dict(payload)
        self._categories = dict(payload.get("categories", {}))

    @property
    def sha256(self) -> str:
        return sha256_file(self.path)

    def position(self, mass: float, category: str) -> dict[str, Any] | None:
        """Where this fit mass sits among held-out thumbnails in the category."""
        entry = self._categories.get(str(category))
        if not isinstance(entry, Mapping) or not entry.get("supported"):
            return None
        distribution = entry.get("distribution")
        if not isinstance(distribution, list) or not distribution:
            return None
        values = np.asarray(distribution, dtype=np.float64)
        percentile = float(np.searchsorted(values, float(mass), side="left"))
        percentile = max(0.0, min(100.0, percentile))
        more_typical = round(100.0 - percentile)
        return {
            "percentile": round(percentile, 1),
            "per_hundred_more_typical": max(0, min(100, more_typical)),
            "per_hundred_less_typical": max(0, min(100, 100 - more_typical)),
            "reference_rows": int(entry.get("rows", 0)),
            "reference_channels": int(entry.get("channels", 0)),
            "median": entry.get("quantiles", {}).get("50"),
        }


@lru_cache(maxsize=1)
def category_taxonomy() -> CategoryTaxonomy:
    return CategoryTaxonomy()


@lru_cache(maxsize=1)
def fit_reference() -> FitReference:
    return FitReference()
