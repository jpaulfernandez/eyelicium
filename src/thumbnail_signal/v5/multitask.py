"""Shared-representation classification and regression for the V5 research track.

This module is deliberately isolated from the active V5 rubric. It learns two
supervised outputs from the same frozen multimodal evidence:

* official YouTube category classification;
* continuous channel-normalized performance regression.

Neither output is used by the creator-facing V5 route.
"""

from __future__ import annotations

import copy
import math
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
import torch
from scipy.stats import spearmanr  # type: ignore[import-untyped]
from sklearn.decomposition import PCA  # type: ignore[import-untyped]
from sklearn.impute import SimpleImputer  # type: ignore[import-untyped]
from sklearn.metrics import (  # type: ignore[import-untyped]
    accuracy_score,
    balanced_accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    log_loss,
    mean_absolute_error,
    mean_squared_error,
    r2_score,
    roc_auc_score,
    top_k_accuracy_score,
)
from sklearn.model_selection import (  # type: ignore[import-untyped]
    StratifiedGroupKFold,
)
from sklearn.preprocessing import StandardScaler  # type: ignore[import-untyped]
from torch import nn
from torch.utils.data import DataLoader, TensorDataset

from thumbnail_signal.v4.evaluation import Fold, pairwise_accuracy


@dataclass(frozen=True)
class SupportedCategories:
    mask: np.ndarray
    order: tuple[str, ...]
    rows: dict[str, int]
    channels: dict[str, int]


@dataclass
class MultimodalPreprocessor:
    """Fold-fitted imputation, embedding compression, and scaling."""

    pca_components: int
    random_state: int
    image_imputer: SimpleImputer | None = None
    title_imputer: SimpleImputer | None = None
    auxiliary_imputer: SimpleImputer | None = None
    image_pca: PCA | None = None
    title_pca: PCA | None = None
    scaler: StandardScaler | None = None

    @staticmethod
    def _matrix(values: np.ndarray, label: str) -> np.ndarray:
        matrix = np.asarray(values, dtype=np.float64).copy()
        if matrix.ndim != 2:
            raise ValueError(f"{label} must be a two-dimensional matrix.")
        matrix[np.isinf(matrix)] = np.nan
        return matrix

    @staticmethod
    def _aligned(
        image: np.ndarray,
        title: np.ndarray,
        auxiliary: np.ndarray,
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        image_values = MultimodalPreprocessor._matrix(image, "Image embeddings")
        title_values = MultimodalPreprocessor._matrix(title, "Title embeddings")
        auxiliary_values = MultimodalPreprocessor._matrix(
            auxiliary,
            "Auxiliary features",
        )
        if not (len(image_values) == len(title_values) == len(auxiliary_values)):
            raise ValueError("Multimodal feature rows must align.")
        return image_values, title_values, auxiliary_values

    def fit(
        self,
        image: np.ndarray,
        title: np.ndarray,
        auxiliary: np.ndarray,
    ) -> MultimodalPreprocessor:
        image_values, title_values, auxiliary_values = self._aligned(
            image,
            title,
            auxiliary,
        )
        maximum_components = min(
            len(image_values),
            image_values.shape[1],
            title_values.shape[1],
        )
        if self.pca_components < 1 or self.pca_components > maximum_components:
            raise ValueError(
                "pca_components must be positive and no larger than the "
                "training rows or embedding dimensions."
            )
        self.image_imputer = SimpleImputer(
            strategy="median",
            keep_empty_features=True,
        )
        self.title_imputer = SimpleImputer(
            strategy="median",
            keep_empty_features=True,
        )
        self.auxiliary_imputer = SimpleImputer(
            strategy="median",
            keep_empty_features=True,
        )
        imputed_image = self.image_imputer.fit_transform(image_values)
        imputed_title = self.title_imputer.fit_transform(title_values)
        imputed_auxiliary = self.auxiliary_imputer.fit_transform(auxiliary_values)
        self.image_pca = PCA(
            n_components=self.pca_components,
            svd_solver="randomized",
            random_state=self.random_state,
        ).fit(imputed_image)
        self.title_pca = PCA(
            n_components=self.pca_components,
            svd_solver="randomized",
            random_state=self.random_state,
        ).fit(imputed_title)
        combined = np.concatenate(
            [
                self.image_pca.transform(imputed_image),
                self.title_pca.transform(imputed_title),
                imputed_auxiliary,
            ],
            axis=1,
        )
        self.scaler = StandardScaler().fit(combined)
        return self

    def transform(
        self,
        image: np.ndarray,
        title: np.ndarray,
        auxiliary: np.ndarray,
    ) -> np.ndarray:
        if any(
            value is None
            for value in (
                self.image_imputer,
                self.title_imputer,
                self.auxiliary_imputer,
                self.image_pca,
                self.title_pca,
                self.scaler,
            )
        ):
            raise RuntimeError("The multimodal preprocessor has not been fitted.")
        image_values, title_values, auxiliary_values = self._aligned(
            image,
            title,
            auxiliary,
        )
        assert self.image_imputer is not None
        assert self.title_imputer is not None
        assert self.auxiliary_imputer is not None
        assert self.image_pca is not None
        assert self.title_pca is not None
        assert self.scaler is not None
        combined = np.concatenate(
            [
                self.image_pca.transform(self.image_imputer.transform(image_values)),
                self.title_pca.transform(self.title_imputer.transform(title_values)),
                self.auxiliary_imputer.transform(auxiliary_values),
            ],
            axis=1,
        )
        transformed = np.asarray(self.scaler.transform(combined), dtype=np.float32)
        if not np.isfinite(transformed).all():
            raise ValueError("Preprocessed multimodal features must be finite.")
        return transformed


class ThumbnailMultiTaskNetwork(nn.Module):
    """Small shared trunk with explicit classification and regression heads."""

    def __init__(
        self,
        *,
        input_dim: int,
        class_count: int,
        hidden_dim: int,
        bottleneck_dim: int,
        dropout: float,
    ) -> None:
        super().__init__()
        if input_dim < 1 or class_count < 2:
            raise ValueError("The network needs inputs and at least two classes.")
        self.trunk = nn.Sequential(
            nn.Linear(input_dim, hidden_dim),
            nn.LayerNorm(hidden_dim),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim, bottleneck_dim),
            nn.GELU(),
            nn.Dropout(dropout / 2.0),
        )
        self.classification_head = nn.Linear(bottleneck_dim, class_count)
        self.regression_head = nn.Linear(bottleneck_dim, 1)
        self.log_task_variances = nn.Parameter(torch.zeros(2, dtype=torch.float32))

    def forward(self, features: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        shared = self.trunk(features)
        logits = self.classification_head(shared)
        regression = self.regression_head(shared).squeeze(-1)
        return logits, regression


@dataclass(frozen=True)
class TrainedMultiTaskModel:
    state_dict: dict[str, torch.Tensor]
    model_kwargs: dict[str, int | float]
    target_mean: float
    target_standard_deviation: float
    training_loss: float
    classification_loss: float
    regression_loss: float
    classification_weight: float
    regression_weight: float
    seed: int


def _network_from_kwargs(
    values: Mapping[str, int | float],
) -> ThumbnailMultiTaskNetwork:
    return ThumbnailMultiTaskNetwork(
        input_dim=int(values["input_dim"]),
        class_count=int(values["class_count"]),
        hidden_dim=int(values["hidden_dim"]),
        bottleneck_dim=int(values["bottleneck_dim"]),
        dropout=float(values["dropout"]),
    )


def title_features(
    rows: Sequence[Mapping[str, Any]],
) -> tuple[np.ndarray, tuple[str, ...]]:
    names = (
        "title_length",
        "title_word_count",
        "title_unique_word_ratio",
        "title_caps_ratio",
        "title_digit_count",
        "title_question",
        "title_exclamation",
        "title_bracket",
    )
    result = np.zeros((len(rows), len(names)), dtype=np.float32)
    for index, row in enumerate(rows):
        title = str(row.get("title") or "")
        words = [
            word for word in title.replace("-", " ").replace("_", " ").split() if word
        ]
        letters = [character for character in title if character.isalpha()]
        result[index] = [
            len(title),
            len(words),
            len({word.casefold() for word in words}) / max(1, len(words)),
            sum(character.isupper() for character in letters) / max(1, len(letters)),
            sum(character.isdigit() for character in title),
            float("?" in title),
            float("!" in title),
            float(any(character in title for character in "[]()")),
        ]
    return result, names


def supported_categories(
    category_ids: Sequence[str | None],
    groups: Sequence[str],
    *,
    minimum_rows: int,
    minimum_channels: int,
) -> SupportedCategories:
    if minimum_rows < 1 or minimum_channels < 1:
        raise ValueError("Category support thresholds must be positive.")
    categories = np.asarray(
        [str(value) if value is not None else "" for value in category_ids]
    )
    channel_values = np.asarray(groups).astype(str)
    if len(categories) != len(channel_values):
        raise ValueError("Category labels and groups must align.")
    row_counts: dict[str, int] = {}
    channel_counts: dict[str, int] = {}
    for category in sorted(set(categories) - {""}):
        category_mask = categories == category
        row_counts[category] = int(category_mask.sum())
        channel_counts[category] = len(np.unique(channel_values[category_mask]))
    order = tuple(
        str(category)
        for category in sorted(
            row_counts,
            key=lambda value: (int(value) if value.isdigit() else math.inf, value),
        )
        if row_counts[category] >= minimum_rows
        and channel_counts[category] >= minimum_channels
    )
    mask = np.isin(categories, order)
    return SupportedCategories(mask, order, row_counts, channel_counts)


def encode_categories(
    category_ids: Sequence[str],
    order: Sequence[str],
) -> np.ndarray:
    positions = {str(value): index for index, value in enumerate(order)}
    if len(positions) != len(order):
        raise ValueError("Category order must contain unique values.")
    unknown = sorted(set(map(str, category_ids)) - set(positions))
    if unknown:
        raise ValueError(f"Unknown category labels: {', '.join(unknown)}")
    return np.asarray([positions[str(value)] for value in category_ids], dtype=np.int64)


def stratified_channel_folds(
    labels: Sequence[int] | np.ndarray,
    groups: Sequence[str] | np.ndarray,
    *,
    n_splits: int,
    seed: int,
) -> list[Fold]:
    y = np.asarray(labels, dtype=np.int64)
    channel = np.asarray(groups).astype(str)
    if len(y) != len(channel) or len(y) == 0:
        raise ValueError("Labels and groups must be non-empty and aligned.")
    splitter = StratifiedGroupKFold(
        n_splits=n_splits,
        shuffle=True,
        random_state=seed,
    )
    placeholder = np.zeros((len(y), 1), dtype=np.float32)
    folds = [
        Fold(tuple(map(int, train)), tuple(map(int, test)))
        for train, test in splitter.split(placeholder, y, channel)
    ]
    all_classes = set(map(int, np.unique(y)))
    for index, fold in enumerate(folds):
        train = np.asarray(fold.train, dtype=int)
        test = np.asarray(fold.test, dtype=int)
        if set(channel[train]) & set(channel[test]):
            raise ValueError(f"Fold {index} leaks channels.")
        missing = all_classes - set(map(int, np.unique(y[train])))
        if missing:
            raise ValueError(
                f"Fold {index} training rows omit class ids: {sorted(missing)}"
            )
    return folds


def _resolve_device(requested: str) -> torch.device:
    if requested == "auto":
        if torch.cuda.is_available():
            return torch.device("cuda")
        if torch.backends.mps.is_available():
            return torch.device("mps")
        return torch.device("cpu")
    if requested == "cuda" and not torch.cuda.is_available():
        raise ValueError("CUDA was requested but is unavailable.")
    if requested == "mps" and not torch.backends.mps.is_available():
        raise ValueError("MPS was requested but is unavailable.")
    if requested not in {"cpu", "cuda", "mps"}:
        raise ValueError("device must be auto, cpu, cuda, or mps.")
    return torch.device(requested)


def _seed_everything(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def _class_weights(labels: np.ndarray, class_count: int) -> np.ndarray:
    counts = np.bincount(labels, minlength=class_count).astype(np.float64)
    if np.any(counts == 0):
        raise ValueError("Every classification class needs training rows.")
    weights = len(labels) / (class_count * counts)
    return np.asarray(weights / weights.mean(), dtype=np.float32)


def train_multitask_model(
    features: np.ndarray,
    target: Sequence[float] | np.ndarray,
    labels: Sequence[int] | np.ndarray,
    *,
    settings: Mapping[str, Any],
    seed: int,
    device: str = "auto",
) -> TrainedMultiTaskModel:
    matrix = np.asarray(features, dtype=np.float32)
    y = np.asarray(target, dtype=np.float64)
    encoded = np.asarray(labels, dtype=np.int64)
    if matrix.ndim != 2 or not (len(matrix) == len(y) == len(encoded)):
        raise ValueError("Training features, target, and labels must align.")
    if not np.isfinite(matrix).all() or not np.isfinite(y).all():
        raise ValueError("Training features and regression targets must be finite.")
    class_count = int(np.max(encoded)) + 1
    if set(map(int, np.unique(encoded))) != set(range(class_count)):
        raise ValueError("Classification labels must be contiguous from zero.")

    _seed_everything(seed)
    torch_device = _resolve_device(device)
    target_mean = float(y.mean())
    target_standard_deviation = float(y.std())
    if not math.isfinite(target_standard_deviation) or target_standard_deviation <= 0:
        raise ValueError("Regression targets must have positive variance.")
    standardized_target = np.asarray(
        (y - target_mean) / target_standard_deviation,
        dtype=np.float32,
    )
    model_kwargs: dict[str, int | float] = {
        "input_dim": int(matrix.shape[1]),
        "class_count": class_count,
        "hidden_dim": int(settings["hidden_dim"]),
        "bottleneck_dim": int(settings["bottleneck_dim"]),
        "dropout": float(settings["dropout"]),
    }
    model = _network_from_kwargs(model_kwargs).to(torch_device)
    class_weights = torch.as_tensor(
        _class_weights(encoded, class_count),
        device=torch_device,
    )
    classification_criterion = nn.CrossEntropyLoss(weight=class_weights)
    regression_criterion = nn.SmoothL1Loss(beta=float(settings["huber_beta"]))
    optimizer = torch.optim.AdamW(
        model.parameters(),
        lr=float(settings["learning_rate"]),
        weight_decay=float(settings["weight_decay"]),
    )
    dataset = TensorDataset(
        torch.from_numpy(matrix),
        torch.from_numpy(standardized_target),
        torch.from_numpy(encoded),
    )
    generator = torch.Generator().manual_seed(seed)
    loader = DataLoader(
        dataset,
        batch_size=int(settings["batch_size"]),
        shuffle=True,
        generator=generator,
        num_workers=0,
        drop_last=False,
    )

    final_total = math.nan
    final_classification = math.nan
    final_regression = math.nan
    model.train()
    for _epoch in range(int(settings["epochs"])):
        total_sum = 0.0
        classification_sum = 0.0
        regression_sum = 0.0
        rows_seen = 0
        for batch_features, batch_target, batch_labels in loader:
            batch_features = batch_features.to(torch_device)
            batch_target = batch_target.to(torch_device)
            batch_labels = batch_labels.to(torch_device)
            optimizer.zero_grad(set_to_none=True)
            logits, regression = model(batch_features)
            classification_loss = classification_criterion(logits, batch_labels)
            regression_loss = regression_criterion(regression, batch_target)
            precision = torch.exp(-model.log_task_variances)
            total_loss = (
                precision[0] * classification_loss
                + model.log_task_variances[0]
                + precision[1] * regression_loss
                + model.log_task_variances[1]
            )
            total_loss.backward()
            nn.utils.clip_grad_norm_(
                model.parameters(),
                max_norm=float(settings["gradient_clip_norm"]),
            )
            optimizer.step()
            batch_rows = len(batch_features)
            rows_seen += batch_rows
            total_sum += float(total_loss.detach().cpu()) * batch_rows
            classification_sum += float(classification_loss.detach().cpu()) * batch_rows
            regression_sum += float(regression_loss.detach().cpu()) * batch_rows
        final_total = total_sum / rows_seen
        final_classification = classification_sum / rows_seen
        final_regression = regression_sum / rows_seen

    copied_state = {
        key: value.detach().cpu().clone()
        for key, value in copy.deepcopy(model.state_dict()).items()
    }
    task_weights = torch.exp(-model.log_task_variances.detach().cpu()).numpy()
    return TrainedMultiTaskModel(
        state_dict=copied_state,
        model_kwargs=model_kwargs,
        target_mean=target_mean,
        target_standard_deviation=target_standard_deviation,
        training_loss=float(final_total),
        classification_loss=float(final_classification),
        regression_loss=float(final_regression),
        classification_weight=float(task_weights[0]),
        regression_weight=float(task_weights[1]),
        seed=seed,
    )


def predict_multitask_model(
    trained: TrainedMultiTaskModel,
    features: np.ndarray,
    *,
    batch_size: int,
    device: str = "auto",
) -> tuple[np.ndarray, np.ndarray]:
    matrix = np.asarray(features, dtype=np.float32)
    if matrix.ndim != 2 or not np.isfinite(matrix).all():
        raise ValueError("Prediction features must be a finite two-dimensional matrix.")
    torch_device = _resolve_device(device)
    model = _network_from_kwargs(trained.model_kwargs)
    model.load_state_dict(trained.state_dict)
    model.to(torch_device)
    model.eval()
    loader = DataLoader(
        TensorDataset(torch.from_numpy(matrix)),
        batch_size=batch_size,
        shuffle=False,
        num_workers=0,
    )
    probability_rows: list[np.ndarray] = []
    regression_rows: list[np.ndarray] = []
    with torch.inference_mode():
        for (batch_features,) in loader:
            logits, standardized = model(batch_features.to(torch_device))
            probability_rows.append(torch.softmax(logits, dim=1).detach().cpu().numpy())
            regression_rows.append(standardized.detach().cpu().numpy())
    probabilities = np.concatenate(probability_rows, axis=0).astype(np.float64)
    standardized_prediction = np.concatenate(regression_rows, axis=0).astype(np.float64)
    regression = (
        standardized_prediction * trained.target_standard_deviation
        + trained.target_mean
    )
    return probabilities, regression


@dataclass
class TitleOnlyPreprocessor:
    """Fold-fitted title compression for the convention-gap regression.

    The image embedding is deliberately absent. Predicting an image's measured
    structure from a representation that has already seen that image would be
    circular, so this path only ever receives title evidence.
    """

    pca_components: int
    random_state: int
    imputer: SimpleImputer | None = None
    pca: PCA | None = None
    scaler: StandardScaler | None = None

    def fit(self, title: np.ndarray, surface: np.ndarray) -> TitleOnlyPreprocessor:
        title_values = MultimodalPreprocessor._matrix(title, "Title embeddings")
        surface_values = MultimodalPreprocessor._matrix(surface, "Title surface")
        if len(title_values) != len(surface_values):
            raise ValueError("Title embedding and surface rows must align.")
        self.imputer = SimpleImputer(strategy="median", keep_empty_features=True)
        imputed = self.imputer.fit_transform(title_values)
        self.pca = PCA(
            n_components=self.pca_components,
            svd_solver="randomized",
            random_state=self.random_state,
        ).fit(imputed)
        combined = np.concatenate([self.pca.transform(imputed), surface_values], axis=1)
        self.scaler = StandardScaler().fit(combined)
        return self

    def transform(self, title: np.ndarray, surface: np.ndarray) -> np.ndarray:
        if self.imputer is None or self.pca is None or self.scaler is None:
            raise RuntimeError("The title preprocessor has not been fitted.")
        title_values = MultimodalPreprocessor._matrix(title, "Title embeddings")
        surface_values = MultimodalPreprocessor._matrix(surface, "Title surface")
        combined = np.concatenate(
            [self.pca.transform(self.imputer.transform(title_values)), surface_values],
            axis=1,
        )
        result = np.asarray(self.scaler.transform(combined), dtype=np.float64)
        if not np.isfinite(result).all():
            raise ValueError("Preprocessed title features must be finite.")
        return result


def fit_temperature(
    probabilities: np.ndarray,
    labels: Sequence[int] | np.ndarray,
    *,
    bounds: tuple[float, float] = (0.25, 10.0),
    steps: int = 200,
) -> float:
    """Find the temperature that minimises held-out negative log likelihood.

    The classifier ranks well but is overconfident, so raw probabilities must
    not be published without this correction.
    """
    probability = np.asarray(probabilities, dtype=np.float64)
    y = np.asarray(labels, dtype=np.int64)
    if probability.ndim != 2 or len(probability) != len(y) or len(y) == 0:
        raise ValueError("Calibration needs aligned non-empty probability rows.")
    logits = np.log(np.clip(probability, 1e-12, None))
    low, high = bounds
    if not 0 < low < high:
        raise ValueError("Temperature bounds must be positive and increasing.")
    grid = np.exp(np.linspace(math.log(low), math.log(high), steps))
    rows = np.arange(len(y))
    best_temperature = 1.0
    best_loss = math.inf
    for temperature in grid:
        scaled = logits / temperature
        scaled -= scaled.max(axis=1, keepdims=True)
        log_norm = np.log(np.exp(scaled).sum(axis=1))
        loss = float(-np.mean(scaled[rows, y] - log_norm))
        if loss < best_loss:
            best_loss = loss
            best_temperature = float(temperature)
    return best_temperature


def apply_temperature(probabilities: np.ndarray, temperature: float) -> np.ndarray:
    """Rescale probabilities by a fitted temperature, preserving their ranking."""
    if not math.isfinite(temperature) or temperature <= 0:
        raise ValueError("Temperature must be a positive finite number.")
    logits = np.log(np.clip(np.asarray(probabilities, dtype=np.float64), 1e-12, None))
    scaled = logits / temperature
    scaled -= scaled.max(axis=1, keepdims=True)
    exponentiated = np.exp(scaled)
    return np.asarray(exponentiated / exponentiated.sum(axis=1, keepdims=True))


def clustered_bootstrap(
    metric: Any,
    groups: Sequence[str] | np.ndarray,
    *,
    resamples: int = 1000,
    seed: int = 20260727,
    confidence: float = 0.95,
) -> dict[str, float | int]:
    """Confidence interval that resamples channels, not rows.

    Rows inside a channel are heavily correlated, so a row-level interval would
    overstate precision by roughly the average channel size.
    """
    channel = np.asarray(groups).astype(str)
    if len(channel) == 0:
        raise ValueError("A clustered bootstrap needs at least one row.")
    unique = np.unique(channel)
    index_by_channel = {name: np.flatnonzero(channel == name) for name in unique}
    generator = np.random.default_rng(seed)
    samples: list[float] = []
    for _ in range(resamples):
        drawn = generator.choice(len(unique), size=len(unique), replace=True)
        rows = np.concatenate([index_by_channel[unique[position]] for position in drawn])
        try:
            value = float(metric(rows))
        except (ValueError, ZeroDivisionError):
            continue
        if math.isfinite(value):
            samples.append(value)
    if not samples:
        raise ValueError("The clustered bootstrap produced no usable resamples.")
    tail = (1.0 - confidence) / 2.0
    low, high = np.percentile(samples, [100 * tail, 100 * (1 - tail)])
    return {
        "low": float(low),
        "high": float(high),
        "resamples": len(samples),
        "channels": len(unique),
    }


def convention_gap_metrics(
    actual: np.ndarray,
    predicted: np.ndarray,
    names: Sequence[str],
) -> dict[str, Any]:
    """Per-measurement accuracy for the title to visual-structure regression."""
    y = np.asarray(actual, dtype=np.float64)
    hat = np.asarray(predicted, dtype=np.float64)
    if y.shape != hat.shape or y.shape[1] != len(names):
        raise ValueError("Convention-gap arrays must align with their names.")
    per_target: dict[str, Any] = {}
    scores: list[float] = []
    for index, name in enumerate(names):
        column = y[:, index]
        estimate = hat[:, index]
        finite = np.isfinite(column) & np.isfinite(estimate)
        if finite.sum() < 8 or float(np.ptp(column[finite])) <= 1e-12:
            continue
        r2 = float(r2_score(column[finite], estimate[finite]))
        rank = spearmanr(column[finite], estimate[finite]).statistic
        per_target[str(name)] = {
            "r2": r2,
            "spearman": float(rank) if np.isfinite(rank) else None,
            "mae": float(mean_absolute_error(column[finite], estimate[finite])),
            "rows": int(finite.sum()),
        }
        scores.append(r2)
    return {
        "targets": len(per_target),
        "mean_r2": float(np.mean(scores)) if scores else None,
        "median_r2": float(np.median(scores)) if scores else None,
        "best_r2": float(np.max(scores)) if scores else None,
        "per_target": per_target,
    }


def expected_calibration_error(
    labels: Sequence[int] | np.ndarray,
    probabilities: np.ndarray,
    *,
    bins: int = 10,
) -> float:
    y = np.asarray(labels, dtype=np.int64)
    probability = np.asarray(probabilities, dtype=np.float64)
    confidence = probability.max(axis=1)
    predicted = probability.argmax(axis=1)
    edges = np.linspace(0.0, 1.0, bins + 1)
    result = 0.0
    for index in range(bins):
        mask = (confidence > edges[index]) & (confidence <= edges[index + 1])
        if index == 0:
            mask |= confidence == 0
        if not mask.any():
            continue
        accuracy = float(np.mean(predicted[mask] == y[mask]))
        average_confidence = float(np.mean(confidence[mask]))
        result += float(mask.mean()) * abs(accuracy - average_confidence)
    return result


def classification_metrics(
    labels: Sequence[int] | np.ndarray,
    probabilities: np.ndarray,
    *,
    class_names: Sequence[str],
) -> dict[str, Any]:
    y = np.asarray(labels, dtype=np.int64)
    probability = np.asarray(probabilities, dtype=np.float64)
    if probability.shape != (len(y), len(class_names)):
        raise ValueError("Class probabilities do not match labels and class names.")
    if not np.isfinite(probability).all() or np.any(probability < 0):
        raise ValueError("Class probabilities must be finite and non-negative.")
    row_sums = probability.sum(axis=1, keepdims=True)
    if np.any(row_sums <= 0):
        raise ValueError("Every probability row must have positive mass.")
    probability = probability / row_sums
    predicted = probability.argmax(axis=1)
    one_hot = np.eye(len(class_names), dtype=np.float64)[y]
    try:
        macro_roc_auc: float | None = float(
            roc_auc_score(y, probability, multi_class="ovr", average="macro")
        )
    except ValueError:
        macro_roc_auc = None
    report = classification_report(
        y,
        predicted,
        labels=list(range(len(class_names))),
        target_names=list(class_names),
        output_dict=True,
        zero_division=0,
    )
    return {
        "rows": len(y),
        "accuracy": float(accuracy_score(y, predicted)),
        "balanced_accuracy": float(balanced_accuracy_score(y, predicted)),
        "macro_f1": float(f1_score(y, predicted, average="macro")),
        "weighted_f1": float(f1_score(y, predicted, average="weighted")),
        "macro_ovr_roc_auc": macro_roc_auc,
        "top_2_accuracy": float(
            top_k_accuracy_score(
                y,
                probability,
                k=min(2, len(class_names)),
                labels=list(range(len(class_names))),
            )
        ),
        "log_loss": float(
            log_loss(y, probability, labels=list(range(len(class_names))))
        ),
        "multiclass_brier": float(
            np.mean(np.sum((probability - one_hot) ** 2, axis=1))
        ),
        "expected_calibration_error": float(expected_calibration_error(y, probability)),
        "confusion_matrix": confusion_matrix(
            y,
            predicted,
            labels=list(range(len(class_names))),
        ).tolist(),
        "per_class": {
            name: {
                key: float(value) if key != "support" else int(value)
                for key, value in dict(report[name]).items()
            }
            for name in class_names
        },
    }


def regression_metrics(
    target: Sequence[float] | np.ndarray,
    prediction: Sequence[float] | np.ndarray,
    groups: Sequence[str] | np.ndarray,
) -> dict[str, Any]:
    y = np.asarray(target, dtype=np.float64)
    predicted = np.asarray(prediction, dtype=np.float64)
    channel = np.asarray(groups).astype(str)
    if not (len(y) == len(predicted) == len(channel)) or len(y) == 0:
        raise ValueError("Regression metrics need aligned non-empty arrays.")
    if not np.isfinite(y).all() or not np.isfinite(predicted).all():
        raise ValueError("Regression metrics require finite values.")
    rank = (
        float(spearmanr(y, predicted).statistic)
        if float(np.ptp(y)) > 1e-12 and float(np.ptp(predicted)) > 1e-12
        else math.nan
    )
    pairwise, pairs = pairwise_accuracy(
        y.tolist(),
        predicted.tolist(),
        channel.tolist(),
    )
    return {
        "rows": len(y),
        "mae": float(mean_absolute_error(y, predicted)),
        "rmse": float(math.sqrt(mean_squared_error(y, predicted))),
        "r2": float(r2_score(y, predicted)),
        "spearman": rank if math.isfinite(rank) else None,
        "pairwise_accuracy": float(pairwise),
        "pairwise_comparisons": int(pairs),
        "prediction_summary": {
            "mean": float(predicted.mean()),
            "standard_deviation": float(predicted.std()),
            "minimum": float(predicted.min()),
            "maximum": float(predicted.max()),
        },
    }
