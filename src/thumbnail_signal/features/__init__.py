"""Feature extraction shared by the training pipeline and the live service.

Training and serving must compute features identically or the model sees a
different input distribution at request time than it was fitted on, so both
paths import ``extract_features`` from here rather than reimplementing it.
"""

from thumbnail_signal.features.extract import (
    FEATURE_NAMES,
    decode_image,
    extract_features,
    extract_image_features,
    extract_title_features,
    feature_vector,
)

__all__ = [
    "FEATURE_NAMES",
    "decode_image",
    "extract_features",
    "extract_image_features",
    "extract_title_features",
    "feature_vector",
]
