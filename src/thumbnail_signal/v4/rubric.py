"""Deterministic seven-criterion v4 research-informed rubric."""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

from thumbnail_signal.features.structural import extract_structural_features
from thumbnail_signal.v4.config import (
    load_json,
    load_yaml,
    resolve_project_path,
    sha256_file,
)
from thumbnail_signal.v4.ocr import (
    OcrResult,
    TesseractRecognizer,
    ocr_word_count_fit,
    title_nonduplication,
)
from thumbnail_signal.v4.semantics import SemanticMeasurer, SemanticResult


def signed_percentile(
    value: float, reference: Sequence[float] | np.ndarray, direction: str
) -> float:
    """Mid-rank corpus percentile signed to the declared research direction."""
    values = np.asarray(reference, dtype=np.float64)
    values = values[np.isfinite(values)]
    if values.size == 0 or not math.isfinite(float(value)):
        raise ValueError("A finite value and non-empty finite reference are required")
    ordered = np.sort(values)
    left = np.searchsorted(ordered, value, side="left")
    right = np.searchsorted(ordered, value, side="right")
    percentile = 100.0 * float(left + right) / (2.0 * len(ordered))
    if direction == "lower":
        percentile = 100.0 - percentile
    elif direction != "higher":
        raise ValueError(f"Unknown research direction: {direction}")
    return float(min(100.0, max(0.0, percentile)))


class ReferenceDistributions:
    """Versioned raw-value distributions used to construct percentiles."""

    def __init__(
        self,
        *,
        config_path: str = "config/v4/rubric.yaml",
        structural_path: str | Path | None = None,
        semantic_path: str | Path | None = None,
        ocr_path: str | Path | None = None,
        niche_scores_path: str | Path | None = None,
        extra: Mapping[str, Sequence[float] | np.ndarray] | None = None,
    ) -> None:
        self.config_path = config_path
        config = load_yaml(config_path)
        self.structural_path = resolve_project_path(
            structural_path or config["reference_corpus"]["structural_features"]
        )
        self.semantic_path = resolve_project_path(
            semantic_path or config["reference_corpus"]["semantic_features"]
        )
        self.ocr_path = resolve_project_path(
            ocr_path or config["reference_corpus"]["ocr_features"]
        )
        self.niche_scores_path = resolve_project_path(
            niche_scores_path or config["reference_corpus"]["niche_scores"]
        )
        self._values: dict[str, np.ndarray] = {}
        self._ordered_values: dict[str, np.ndarray] = {}
        self._evidence_cache: dict[str, Any] | None = None
        self._niche_scores_cache: dict[str, Any] | None = None
        self._load_npz(self.structural_path, matrix_key="S", names_key="names")
        if self.semantic_path.exists():
            self._load_npz(self.semantic_path, matrix_key="values", names_key="names")
        if self.ocr_path.exists():
            self._load_npz(self.ocr_path, matrix_key="values", names_key="names")
        for key, values in (extra or {}).items():
            self._values[str(key)] = np.asarray(values, dtype=np.float64)

    def _load_npz(self, path: Path, *, matrix_key: str, names_key: str) -> None:
        if not path.exists():
            return
        with np.load(path, allow_pickle=False) as payload:
            if matrix_key not in payload.files or names_key not in payload.files:
                return
            matrix = np.asarray(payload[matrix_key], dtype=np.float64)
            names = [str(name) for name in payload[names_key]]
        if matrix.ndim != 2 or matrix.shape[1] != len(names):
            raise ValueError(f"Reference matrix shape does not match names in {path}")
        for index, name in enumerate(names):
            self._values[name] = matrix[:, index]

    def get(self, key: str) -> np.ndarray | None:
        return self._values.get(key)

    def has(self, key: str) -> bool:
        values = self.get(key)
        return values is not None and bool(np.isfinite(values).any())

    def signed_percentile(self, key: str, value: float, direction: str) -> float:
        """Return a percentile without resorting the frozen corpus per request."""
        ordered = self._ordered_values.get(key)
        if ordered is None:
            values = self.get(key)
            if values is None:
                raise KeyError(key)
            finite = np.asarray(values, dtype=np.float64)
            ordered = np.sort(finite[np.isfinite(finite)])
            self._ordered_values[key] = ordered
        if ordered.size == 0 or not math.isfinite(float(value)):
            raise ValueError(
                "A finite value and non-empty finite reference are required"
            )
        left = np.searchsorted(ordered, value, side="left")
        right = np.searchsorted(ordered, value, side="right")
        percentile = 100.0 * float(left + right) / (2.0 * len(ordered))
        if direction == "lower":
            percentile = 100.0 - percentile
        elif direction != "higher":
            raise ValueError(f"Unknown research direction: {direction}")
        return float(min(100.0, max(0.0, percentile)))

    @property
    def available_dimensions(self) -> tuple[str, ...]:
        return tuple(sorted(self._values))

    def niche_context_scores(self, niche: str | None) -> dict[str, list[float]]:
        """Load score distributions for the requested versioned niche."""
        if not self.niche_scores_path.exists():
            return {}
        if self._niche_scores_cache is None:
            payload = json.loads(self.niche_scores_path.read_text(encoding="utf-8"))
            if not isinstance(payload, dict) or not isinstance(
                payload.get("niches"), dict
            ):
                raise TypeError("The niche rubric reference must contain niches.")
            self._niche_scores_cache = payload
        niches = self._niche_scores_cache["niches"]
        selected = niches.get(str(niche or "")) or niches.get("general")
        if not isinstance(selected, dict):
            return {}
        return {
            str(key): [float(value) for value in values]
            for key, values in selected.items()
            if isinstance(values, list)
        }

    def evidence(self) -> dict[str, Any]:
        if self._evidence_cache is not None:
            return dict(self._evidence_cache)
        evidence: dict[str, Any] = {
            "structural_reference": str(
                self.structural_path.relative_to(resolve_project_path("."))
            ),
            "structural_reference_sha256": sha256_file(self.structural_path),
        }
        if self.semantic_path.exists():
            evidence.update(
                {
                    "semantic_reference": str(
                        self.semantic_path.relative_to(resolve_project_path("."))
                    ),
                    "semantic_reference_sha256": sha256_file(self.semantic_path),
                }
            )
        else:
            evidence["semantic_reference"] = None
            evidence["semantic_reference_reason"] = (
                "The v4 semantic corpus reference has not been built."
            )
        if self.ocr_path.exists():
            evidence.update(
                {
                    "ocr_reference": str(
                        self.ocr_path.relative_to(resolve_project_path("."))
                    ),
                    "ocr_reference_sha256": sha256_file(self.ocr_path),
                }
            )
        else:
            evidence["ocr_reference"] = None
            evidence["ocr_reference_reason"] = (
                "The v4 OCR corpus reference has not been built."
            )
        if self.niche_scores_path.exists():
            evidence.update(
                {
                    "niche_scores_reference": str(
                        self.niche_scores_path.relative_to(resolve_project_path("."))
                    ),
                    "niche_scores_reference_sha256": sha256_file(
                        self.niche_scores_path
                    ),
                }
            )
        else:
            evidence["niche_scores_reference"] = None
            evidence["niche_scores_reference_reason"] = (
                "The v4 niche rubric reference has not been built."
            )
        self._evidence_cache = evidence
        return dict(evidence)


@lru_cache(maxsize=1)
def _corpus_directions() -> dict[str, bool]:
    artifact = load_json("artifacts/diagnostics/structural.json")
    return {
        str(row["feature"]): bool(row["higher_is_better"])
        for row in artifact.get("univariate_structural", [])
        if isinstance(row, dict) and "feature" in row and "higher_is_better" in row
    }


def _agreement(key: str, research_direction: str) -> str:
    corpus = _corpus_directions().get(key)
    if corpus is None:
        return "not_tested"
    research_higher = research_direction == "higher"
    return "agreed" if corpus == research_higher else "disagreed"


def _criterion_agreement(inputs: list[dict[str, Any]]) -> str:
    tested = {
        row["corpus_agreement"]
        for row in inputs
        if row.get("corpus_agreement") in {"agreed", "disagreed"}
    }
    if not tested:
        return "not_tested"
    if len(tested) == 1:
        return next(iter(tested))
    return "mixed"


def _band_for(score: float | None, reference: Sequence[float] | None) -> str | None:
    if score is None or reference is None:
        return None
    values = np.asarray(reference, dtype=np.float64)
    values = values[np.isfinite(values)]
    if values.size < 4:
        return None
    q1, q3 = np.percentile(values, [25, 75])
    if score >= q3:
        return "strong"
    if score < q1:
        return "needs_attention"
    return "mixed"


@dataclass
class RubricMeasurement:
    rubric: dict[str, Any]
    raw_values: dict[str, float]
    semantic: SemanticResult
    ocr: OcrResult


class RubricEngine:
    def __init__(
        self,
        *,
        config_path: str = "config/v4/rubric.yaml",
        references: ReferenceDistributions | None = None,
        ocr_recognizer: TesseractRecognizer | None = None,
        semantic_measurer: SemanticMeasurer | None = None,
    ) -> None:
        self.config_path = config_path
        self.config = load_yaml(config_path)
        self.references = references or ReferenceDistributions(config_path=config_path)
        self.ocr_recognizer = ocr_recognizer or TesseractRecognizer()
        self.semantic_measurer = semantic_measurer or SemanticMeasurer()

    def measure(
        self,
        image_bgr: np.ndarray,
        title: str,
        *,
        niche: str | None = None,
        recent_channel_embeddings: list[np.ndarray] | None = None,
        context_scores: Mapping[str, Sequence[float]] | None = None,
        band_reference: str | None = None,
        structural_features: Mapping[str, float] | None = None,
        raw_overrides: Mapping[str, float] | None = None,
    ) -> RubricMeasurement:
        structural = dict(structural_features or extract_structural_features(image_bgr))
        text_present = structural.get("textd_box_count", 0.0) > 0.0
        if text_present:
            ocr = self.ocr_recognizer.recognize(image_bgr)
        else:
            ocr = OcrResult(
                available=True,
                text="",
                words=(),
                engine="not-required-no-text",
            )

        semantic = self.semantic_measurer.measure(
            image_bgr,
            title,
            niche=niche,
            recent_channel_embeddings=recent_channel_embeddings,
        )
        raw_values = dict(structural)
        raw_values.update(semantic.values)
        if ocr.available:
            raw_values["ocr_word_count_fit"] = ocr_word_count_fit(ocr.words)
            raw_values["ocr_title_nonduplication"] = title_nonduplication(
                ocr.words, title
            )
        raw_values.update({str(k): float(v) for k, v in (raw_overrides or {}).items()})

        rubric = self.score(
            raw_values,
            text_present=text_present,
            context_scores=context_scores,
            band_reference=band_reference,
            semantic_reason=semantic.reason,
            ocr_reason=ocr.reason,
        )
        rubric["recognition"] = {
            "available": ocr.available,
            "engine": ocr.engine,
            "text": ocr.text if ocr.available else None,
            "word_count": len(ocr.words) if ocr.available else None,
            "reason": ocr.reason,
        }
        rubric["semantic_model"] = {
            "available": semantic.available,
            "model_id": semantic.model_id,
            "revision": semantic.model_revision,
            "reason": semantic.reason,
        }
        return RubricMeasurement(
            rubric=rubric,
            raw_values=raw_values,
            semantic=semantic,
            ocr=ocr,
        )

    def score(
        self,
        raw_values: Mapping[str, float],
        *,
        text_present: bool,
        context_scores: Mapping[str, Sequence[float]] | None = None,
        band_reference: str | None = None,
        semantic_reason: str | None = None,
        ocr_reason: str | None = None,
    ) -> dict[str, Any]:
        criteria: list[dict[str, Any]] = []
        available_dimensions: list[str] = []
        weighted_score = 0.0
        score_coverage = 0.0

        for criterion_key, criterion_config in self.config["criteria"].items():
            configured = list(criterion_config["subfeatures"])
            explicit_weights = [row.get("weight") for row in configured]
            if any(weight is not None for weight in explicit_weights):
                subweights = [
                    float(weight) if weight is not None else 0.0
                    for weight in explicit_weights
                ]
            else:
                subweights = [1.0 / len(configured)] * len(configured)

            measured_inputs: list[dict[str, Any]] = []
            criterion_weighted = 0.0
            criterion_coverage = 0.0
            for subfeature, subweight in zip(configured, subweights):
                key = str(subfeature["key"])
                direction = str(subfeature["direction"])
                no_text_credit = (
                    bool(subfeature.get("text_specific")) and not text_present
                )
                raw_value = raw_values.get(key)
                reference = self.references.get(key)
                percentile: float | None = None
                reason: str | None = None
                source = "measured"

                if no_text_credit:
                    percentile = 100.0
                    raw_value = raw_value if raw_value is not None else 0.0
                    source = "full_credit_no_text"
                elif raw_value is None:
                    if key.startswith("clip_"):
                        reason = (
                            semantic_reason or "Semantic measurement is unavailable."
                        )
                    elif key.startswith("ocr_"):
                        reason = ocr_reason or "OCR recognition is unavailable."
                    else:
                        reason = "The raw measurement is unavailable."
                elif reference is None:
                    reason = (
                        "No versioned corpus reference exists for this measurement."
                    )
                else:
                    percentile = self.references.signed_percentile(
                        key, raw_value, direction
                    )

                available = percentile is not None
                if available:
                    assert percentile is not None
                    available_dimensions.append(key)
                    criterion_weighted += subweight * float(percentile)
                    criterion_coverage += subweight

                measured_inputs.append(
                    {
                        "key": key,
                        "raw_value": (
                            round(float(raw_value), 6)
                            if raw_value is not None and math.isfinite(float(raw_value))
                            else None
                        ),
                        "signed_percentile": (
                            round(float(percentile), 2)
                            if percentile is not None
                            else None
                        ),
                        "research_direction": direction,
                        "available": available,
                        "reason": reason,
                        "credit_source": source,
                        "corpus_agreement": (
                            _agreement(key, direction)
                            if self.config.get("corpus_agreement_enabled", True)
                            else "not_tested"
                        ),
                    }
                )

            score = (
                criterion_weighted / criterion_coverage
                if criterion_coverage > 0
                else None
            )
            declared_weight = float(criterion_config["weight"])
            weighted_score += declared_weight * criterion_weighted
            score_coverage += declared_weight * criterion_coverage
            reference_scores = (context_scores or {}).get(criterion_key)
            criteria.append(
                {
                    "key": criterion_key,
                    "label": criterion_config["label"],
                    "declared_weight": declared_weight,
                    "formula": criterion_config["formula"],
                    "evidence_type": criterion_config["evidence_type"],
                    "sources": list(criterion_config["sources"]),
                    "score": round(float(score), 2) if score is not None else None,
                    "coverage": round(float(criterion_coverage), 4),
                    "band": _band_for(score, reference_scores),
                    "band_reference": (
                        band_reference or "provided_context_quartiles"
                        if reference_scores is not None
                        else "unavailable"
                    ),
                    "corpus_direction": _criterion_agreement(measured_inputs),
                    "measured_inputs": measured_inputs,
                }
            )

        minimum = float(self.config["minimum_score_coverage"])
        overall_score = (
            weighted_score / score_coverage if score_coverage >= minimum else None
        )
        overall_reference = (context_scores or {}).get("overall")
        return {
            "version": self.config["version"],
            "label": self.config["label"],
            "score": (
                round(float(overall_score), 2) if overall_score is not None else None
            ),
            "score_coverage": round(float(score_coverage), 4),
            "minimum_score_coverage": minimum,
            "available": overall_score is not None,
            "withheld_reason": (
                None
                if overall_score is not None
                else (
                    f"Overall score requires at least {minimum:.0%} measured "
                    f"coverage; this analysis has {score_coverage:.0%}."
                )
            ),
            "band": _band_for(overall_score, overall_reference),
            "band_reference": (
                band_reference or "provided_context_quartiles"
                if overall_reference is not None
                else "unavailable"
            ),
            "criteria": criteria,
            "available_dimensions": sorted(set(available_dimensions)),
            "reference": {
                **self.config["reference_corpus"],
                **self.references.evidence(),
            },
        }


def rank_rubric_candidates(
    candidates: Sequence[dict[str, Any]],
) -> dict[str, Any]:
    if len(candidates) not in {2, 3}:
        raise ValueError("Rubric ranking requires two or three candidates.")
    dimension_sets = [
        tuple(candidate.get("available_dimensions", [])) for candidate in candidates
    ]
    if len(set(dimension_sets)) != 1:
        return {
            "available": False,
            "reason": "Every candidate must use the same measured dimensions.",
            "ordering": [],
        }
    if any(candidate.get("score") is None for candidate in candidates):
        return {
            "available": False,
            "reason": "Every candidate must meet the 80% rubric coverage threshold.",
            "ordering": [],
        }
    ordering = sorted(
        range(len(candidates)),
        key=lambda index: (-float(candidates[index]["score"]), index),
    )
    return {
        "available": True,
        "reason": None,
        "ordering": [
            {
                "candidate": index + 1,
                "score": candidates[index]["score"],
                "rank": rank + 1,
            }
            for rank, index in enumerate(ordering)
        ],
    }


def criterion_difference_heatmap(
    candidates: Sequence[dict[str, Any]],
) -> list[dict[str, Any]]:
    by_candidate = [
        {criterion["key"]: criterion for criterion in candidate["criteria"]}
        for candidate in candidates
    ]
    keys = [criterion["key"] for criterion in candidates[0]["criteria"]]
    rows = []
    for key in keys:
        scores = [
            mapping[key].get("score") if key in mapping else None
            for mapping in by_candidate
        ]
        available_scores = [float(score) for score in scores if score is not None]
        rows.append(
            {
                "criterion": key,
                "label": by_candidate[0][key]["label"],
                "scores": scores,
                "spread": (
                    round(max(available_scores) - min(available_scores), 2)
                    if len(available_scores) == len(candidates)
                    else None
                ),
            }
        )
    return rows
