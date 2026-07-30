from __future__ import annotations

from typing import Any, Self

import numpy as np

from thumbnail_signal.collect import statistics
from thumbnail_signal.v5.multitask import (
    MultimodalPreprocessor,
    classification_metrics,
    encode_categories,
    predict_multitask_model,
    regression_metrics,
    stratified_channel_folds,
    supported_categories,
    train_multitask_model,
)


class _FakeResponse:
    status_code = 200

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict[str, Any]:
        return {
            "items": [
                {
                    "id": "video-1",
                    "statistics": {
                        "viewCount": "1200",
                        "likeCount": "120",
                        "commentCount": "12",
                    },
                    "contentDetails": {"duration": "PT5M2S"},
                    "snippet": {
                        "channelId": "channel-1",
                        "channelTitle": "Channel",
                        "title": "Example",
                        "publishedAt": "2026-01-01T00:00:00Z",
                        "categoryId": "27",
                    },
                }
            ]
        }


class _FakeClient:
    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def get(self, *_args: object, **_kwargs: object) -> _FakeResponse:
        return _FakeResponse()


def test_statistics_collection_retains_official_category(
    monkeypatch: Any,
) -> None:
    monkeypatch.setattr(statistics.httpx, "Client", lambda **_kwargs: _FakeClient())
    result = statistics.fetch_statistics(["video-1"], "key")
    assert result["video-1"]["youtube_category_id"] == "27"
    assert result["video-1"]["duration_seconds"] == 302


def test_category_support_and_grouped_folds_are_channel_safe() -> None:
    categories: list[str] = []
    groups: list[str] = []
    for category in ("1", "10", "27"):
        for channel in range(6):
            categories.extend([category, category])
            groups.extend([f"{category}-{channel}", f"{category}-{channel}"])
    support = supported_categories(
        categories,
        groups,
        minimum_rows=10,
        minimum_channels=5,
    )
    assert support.order == ("1", "10", "27")
    labels = encode_categories(categories, support.order)
    folds = stratified_channel_folds(labels, groups, n_splits=3, seed=17)
    tested: list[int] = []
    group_values = np.asarray(groups)
    for fold in folds:
        train = np.asarray(fold.train)
        test = np.asarray(fold.test)
        assert not set(group_values[train]) & set(group_values[test])
        tested.extend(map(int, test))
    assert sorted(tested) == list(range(len(categories)))


def test_preprocessor_is_fold_fitted_and_finite() -> None:
    rng = np.random.default_rng(17)
    image = rng.normal(size=(30, 8)).astype(np.float32)
    title = rng.normal(size=(30, 8)).astype(np.float32)
    auxiliary = rng.normal(size=(30, 4)).astype(np.float32)
    auxiliary[0, 0] = np.nan
    transformed = (
        MultimodalPreprocessor(
            pca_components=3,
            random_state=17,
        )
        .fit(image[:20], title[:20], auxiliary[:20])
        .transform(
            image[20:],
            title[20:],
            auxiliary[20:],
        )
    )
    assert transformed.shape == (10, 10)
    assert np.isfinite(transformed).all()


def test_multitask_model_trains_and_predicts_both_heads() -> None:
    rng = np.random.default_rng(29)
    row_count = 90
    features = rng.normal(size=(row_count, 10)).astype(np.float32)
    labels = np.argmax(features[:, :3], axis=1).astype(np.int64)
    target = (0.7 * features[:, 3] - 0.4 * features[:, 4]).astype(np.float64)
    trained = train_multitask_model(
        features,
        target,
        labels,
        settings={
            "hidden_dim": 16,
            "bottleneck_dim": 8,
            "dropout": 0.1,
            "epochs": 4,
            "batch_size": 30,
            "learning_rate": 0.01,
            "weight_decay": 0.0001,
            "huber_beta": 0.5,
            "gradient_clip_norm": 1.0,
        },
        seed=29,
        device="cpu",
    )
    probabilities, regression = predict_multitask_model(
        trained,
        features,
        batch_size=45,
        device="cpu",
    )
    assert row_count == len(probabilities) == len(regression)
    assert probabilities.shape == (90, 3)
    assert np.allclose(probabilities.sum(axis=1), 1.0)
    assert np.isfinite(regression).all()
    assert np.isfinite(trained.classification_loss)
    assert np.isfinite(trained.regression_loss)
    assert trained.classification_weight > 0
    assert trained.regression_weight > 0


def test_multitask_metrics_cover_classification_and_regression() -> None:
    labels = np.asarray([0, 1, 2, 0, 1, 2])
    probabilities = np.eye(3)[labels] * 0.9 + 0.1 / 3.0
    classification = classification_metrics(
        labels,
        probabilities,
        class_names=["one", "two", "three"],
    )
    assert classification["macro_f1"] == 1.0
    assert classification["balanced_accuracy"] == 1.0

    target = np.asarray([-2.0, -1.0, 0.0, 1.0, 2.0, 3.0])
    regression = regression_metrics(
        target,
        target.copy(),
        ["a", "a", "a", "b", "b", "b"],
    )
    assert regression["mae"] == 0.0
    assert regression["r2"] == 1.0
    assert regression["pairwise_accuracy"] == 1.0
