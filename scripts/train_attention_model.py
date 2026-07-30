"""Train the human first-look research-preview model.

The target is the selected thumbnail in each survey choice set.  The
conditional-logit fit includes category and exact screen-position controls, so
the packaged image coefficients do not simply learn which grid cells were
clicked most often.  CTR, views, titles, and channel performance are never
used.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from scipy.optimize import minimize

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from thumbnail_signal.attention.model import ARTIFACT_SCHEMA
from thumbnail_signal.features import extract_image_features

DEFAULT_EXPORT = (
    ROOT
    / "artifacts"
    / "study"
    / "exports"
    / "first-look-general-v1-2026-07-29T06-12-55.979Z"
    / "trials.csv"
)
DEFAULT_SOURCE_MAP = (
    ROOT / "artifacts" / "study" / "first-look-general-v1-source-map.json"
)
DEFAULT_OUTPUT = (
    ROOT / "artifacts" / "attention" / "first-look-general-v1.json"
)

FEATURE_NAMES = [
    "brightness_mean",
    "brightness_std",
    "contrast_rms",
    "saturation_mean",
    "saturation_std",
    "vivid_pixel_frac",
    "colorfulness",
    "hue_entropy",
    "dominant_color_frac",
    "edge_density",
    "detail_energy",
    "center_border_contrast",
    "luma_third_spread",
    "text_area_frac",
    "text_region_count",
    "text_band_concentration",
    "skin_area_frac",
    "largest_skin_blob_frac",
    "skin_blob_count",
]

PROTOCOLS = {
    "mobile": {"source": "mobile10", "positions": 10, "confidence": "low"},
    "desktop": {"source": "desktop20", "positions": 20, "confidence": "very_low"},
}


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--trials", default=str(DEFAULT_EXPORT))
    parser.add_argument("--source-map", default=str(DEFAULT_SOURCE_MAP))
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    parser.add_argument("--bootstrap-resamples", type=int, default=64)
    parser.add_argument("--regularization", type=float, default=10.0)
    return parser.parse_args()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_trials(path: Path) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if str(row["session_completed"]).lower() != "true":
                continue
            order = json.loads(row["stimulus_order_json"])
            selected = str(row["selected_stimulus_id"])
            if selected not in order:
                raise ValueError(f"Selected stimulus {selected} is absent from its set.")
            result.append(
                {
                    "session": str(row["session_id"]),
                    "participant": str(row["participant_id"]),
                    "protocol": str(row["protocol_mode"]),
                    "grid": str(row["grid_id"]),
                    "order": list(map(str, order)),
                    "chosen_index": int(order.index(selected)),
                    "selected_position": int(row["selected_position"]),
                    "usage_frequency": str(row["usage_frequency"]),
                    "content_familiarity": str(row["content_familiarity"]),
                }
            )
    if not result:
        raise ValueError("No completed survey trials were found.")
    return result


def _extract_reference(
    source_map: dict[str, Any],
) -> tuple[dict[str, dict[str, Any]], np.ndarray]:
    stimuli = {
        str(row["stimulusId"]): row for row in source_map.get("stimuli", [])
    }
    if not stimuli:
        raise ValueError("The source map contains no stimuli.")
    matrix = np.zeros((len(stimuli), len(FEATURE_NAMES)), dtype=float)
    for index, (stimulus_id, row) in enumerate(stimuli.items()):
        source = ROOT / str(row["sourcePath"])
        image = cv2.imread(str(source))
        if image is None:
            raise ValueError(f"Could not read source thumbnail for {stimulus_id}.")
        measured = extract_image_features(image)
        matrix[index] = [float(measured[name]) for name in FEATURE_NAMES]
        if (index + 1) % 100 == 0:
            print(f"Measured {index + 1}/{len(stimuli)} study thumbnails.", flush=True)
    return stimuli, matrix


def _design(
    *,
    trials: list[dict[str, Any]],
    stimuli: dict[str, dict[str, Any]],
    standardized: dict[str, np.ndarray],
    category_order: list[str],
    positions: int,
    include_image: bool,
) -> tuple[list[np.ndarray], np.ndarray]:
    category_index = {
        category: index for index, category in enumerate(category_order[1:])
    }
    image_columns = len(FEATURE_NAMES) if include_image else 0
    category_columns = len(category_order) - 1
    position_columns = positions - 1
    column_count = image_columns + category_columns + position_columns
    matrices: list[np.ndarray] = []
    targets: list[int] = []
    for trial in trials:
        order = trial["order"]
        matrix = np.zeros((len(order), column_count), dtype=float)
        for position, stimulus_id in enumerate(order):
            offset = 0
            if include_image:
                matrix[position, :image_columns] = standardized[stimulus_id]
                offset += image_columns
            category = str(stimuli[stimulus_id]["studyCategory"])
            if category in category_index:
                matrix[position, offset + category_index[category]] = 1.0
            offset += category_columns
            if position > 0:
                matrix[position, offset + position - 1] = 1.0
        matrices.append(matrix)
        targets.append(int(trial["chosen_index"]))
    return matrices, np.asarray(targets, dtype=int)


def _fit(
    matrices: list[np.ndarray],
    targets: np.ndarray,
    regularization: float,
) -> np.ndarray:
    columns = matrices[0].shape[1]

    def objective(weights: np.ndarray) -> tuple[float, np.ndarray]:
        loss = 0.5 * regularization * float(weights @ weights)
        gradient = regularization * weights.copy()
        for matrix, target in zip(matrices, targets):
            utility = matrix @ weights
            maximum = float(np.max(utility))
            exponent = np.exp(utility - maximum)
            probabilities = exponent / exponent.sum()
            loss += float(np.log(exponent.sum()) + maximum - utility[target])
            gradient += matrix.T @ probabilities - matrix[target]
        return loss, gradient

    result = minimize(
        objective,
        np.zeros(columns, dtype=float),
        jac=True,
        method="L-BFGS-B",
        options={"maxiter": 500, "ftol": 1e-10},
    )
    if not result.success:
        raise RuntimeError(f"Conditional-logit fit failed: {result.message}")
    return np.asarray(result.x, dtype=float)


def _predict_metrics(
    matrices: Iterable[np.ndarray],
    targets: Iterable[int],
    weights: np.ndarray,
) -> dict[str, float]:
    chosen_probabilities: list[float] = []
    correct: list[bool] = []
    log_losses: list[float] = []
    for matrix, target in zip(matrices, targets):
        utility = matrix @ weights
        utility -= utility.max()
        probabilities = np.exp(utility)
        probabilities /= probabilities.sum()
        chosen = float(probabilities[target])
        chosen_probabilities.append(chosen)
        correct.append(int(np.argmax(probabilities)) == int(target))
        log_losses.append(-float(np.log(max(chosen, 1e-15))))
    return {
        "mean_chosen_probability": float(np.mean(chosen_probabilities)),
        "top1_accuracy": float(np.mean(correct)),
        "log_loss": float(np.mean(log_losses)),
    }


def _cross_validate(
    *,
    trials: list[dict[str, Any]],
    stimuli: dict[str, dict[str, Any]],
    raw_features: dict[str, np.ndarray],
    category_order: list[str],
    positions: int,
    regularization: float,
) -> dict[str, Any]:
    grids = sorted({str(row["grid"]) for row in trials})
    folds = [set(grids[index::5]) for index in range(5)]
    by_model: dict[str, dict[str, list[float]]] = {
        "category_position": defaultdict(list),
        "category_position_image": defaultdict(list),
    }
    for held_out in folds:
        train_rows = [row for row in trials if row["grid"] not in held_out]
        test_rows = [row for row in trials if row["grid"] in held_out]
        if not test_rows:
            continue
        train_stimulus_ids = sorted(
            {stimulus_id for row in train_rows for stimulus_id in row["order"]}
        )
        train_feature_matrix = np.stack(
            [raw_features[stimulus_id] for stimulus_id in train_stimulus_ids]
        )
        fold_mean = train_feature_matrix.mean(axis=0)
        fold_scale = train_feature_matrix.std(axis=0)
        fold_scale[fold_scale < 1e-8] = 1.0
        fold_standardized = {
            stimulus_id: (features - fold_mean) / fold_scale
            for stimulus_id, features in raw_features.items()
        }
        for name, include_image in (
            ("category_position", False),
            ("category_position_image", True),
        ):
            train_x, train_y = _design(
                trials=train_rows,
                stimuli=stimuli,
                standardized=fold_standardized,
                category_order=category_order,
                positions=positions,
                include_image=include_image,
            )
            test_x, test_y = _design(
                trials=test_rows,
                stimuli=stimuli,
                standardized=fold_standardized,
                category_order=category_order,
                positions=positions,
                include_image=include_image,
            )
            weights = _fit(train_x, train_y, regularization)
            metrics = _predict_metrics(test_x, test_y, weights)
            for key, value in metrics.items():
                by_model[name][key].append(value)
    aggregate = {
        model: {
            key: float(np.mean(values))
            for key, values in metrics.items()
        }
        for model, metrics in by_model.items()
    }
    full = aggregate["category_position_image"]
    baseline = aggregate["category_position"]
    return {
        "folds": 5,
        "split_unit": "fixed_grid",
        "baseline": baseline,
        "full_model": full,
        "image_probability_lift": (
            full["mean_chosen_probability"]
            - baseline["mean_chosen_probability"]
        ),
        "image_top1_lift": (
            full["top1_accuracy"] - baseline["top1_accuracy"]
        ),
        "image_log_loss_change": full["log_loss"] - baseline["log_loss"],
    }


def _bootstrap_image_coefficients(
    *,
    trials: list[dict[str, Any]],
    stimuli: dict[str, dict[str, Any]],
    standardized: dict[str, np.ndarray],
    category_order: list[str],
    positions: int,
    regularization: float,
    resamples: int,
    seed: int,
) -> list[list[float]]:
    by_session: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in trials:
        by_session[str(row["session"])].append(row)
    sessions = sorted(by_session)
    rng = np.random.default_rng(seed)
    coefficients: list[list[float]] = []
    for index in range(resamples):
        sampled = rng.choice(sessions, size=len(sessions), replace=True)
        rows = [row for session in sampled for row in by_session[str(session)]]
        matrices, targets = _design(
            trials=rows,
            stimuli=stimuli,
            standardized=standardized,
            category_order=category_order,
            positions=positions,
            include_image=True,
        )
        weights = _fit(matrices, targets, regularization)
        coefficients.append(weights[: len(FEATURE_NAMES)].tolist())
        if (index + 1) % 16 == 0:
            print(f"  bootstrap {index + 1}/{resamples}", flush=True)
    return coefficients


def _position_summary(trials: list[dict[str, Any]], protocol: str) -> dict[str, Any]:
    selected = [int(row["selected_position"]) for row in trials]
    if protocol == "mobile10":
        centre = {4, 5}
        expected = 0.20
    else:
        centre = {7, 12}
        expected = 0.10
    observed = sum(position in centre for position in selected) / len(selected)
    return {
        "centre_positions": sorted(centre),
        "observed_share": float(observed),
        "uniform_expected_share": expected,
        "difference": float(observed - expected),
    }


def train(args: argparse.Namespace) -> dict[str, Any]:
    trials_path = Path(args.trials).resolve()
    source_map_path = Path(args.source_map).resolve()
    output_path = Path(args.output).resolve()
    source_map = json.loads(source_map_path.read_text(encoding="utf-8"))
    trials = _load_trials(trials_path)
    stimuli, raw_matrix = _extract_reference(source_map)
    missing = {
        stimulus_id
        for row in trials
        for stimulus_id in row["order"]
        if stimulus_id not in stimuli
    }
    if missing:
        raise ValueError(f"{len(missing)} trial stimuli are absent from the source map.")

    mean = raw_matrix.mean(axis=0)
    scale = raw_matrix.std(axis=0)
    scale[scale < 1e-8] = 1.0
    standardized_matrix = (raw_matrix - mean) / scale
    standardized = {
        stimulus_id: standardized_matrix[index]
        for index, stimulus_id in enumerate(stimuli)
    }
    raw_features = {
        stimulus_id: raw_matrix[index]
        for index, stimulus_id in enumerate(stimuli)
    }
    category_order = sorted(
        {str(row["studyCategory"]) for row in stimuli.values()}
    )

    models: dict[str, Any] = {}
    for device, definition in PROTOCOLS.items():
        protocol = str(definition["source"])
        device_trials = [row for row in trials if row["protocol"] == protocol]
        if not device_trials:
            raise ValueError(f"No completed {protocol} trials were found.")
        print(f"Fitting {device} model on {len(device_trials)} choices.", flush=True)
        matrices, targets = _design(
            trials=device_trials,
            stimuli=stimuli,
            standardized=standardized,
            category_order=category_order,
            positions=int(definition["positions"]),
            include_image=True,
        )
        weights = _fit(matrices, targets, float(args.regularization))
        validation = _cross_validate(
            trials=device_trials,
            stimuli=stimuli,
            raw_features=raw_features,
            category_order=category_order,
            positions=int(definition["positions"]),
            regularization=float(args.regularization),
        )
        print(
            "  held-out image lift "
            f"{validation['image_probability_lift'] * 100:+.2f} percentage points",
            flush=True,
        )
        bootstrap = _bootstrap_image_coefficients(
            trials=device_trials,
            stimuli=stimuli,
            standardized=standardized,
            category_order=category_order,
            positions=int(definition["positions"]),
            regularization=float(args.regularization),
            resamples=int(args.bootstrap_resamples),
            seed=20260729 + (0 if device == "mobile" else 1),
        )
        sessions = {str(row["session"]) for row in device_trials}
        models[device] = {
            "protocol": protocol,
            "choice_set_size": int(definition["positions"]),
            "completed_sessions": len(sessions),
            "choice_trials": len(device_trials),
            "confidence": str(definition["confidence"]),
            "regularization": float(args.regularization),
            "image_coefficients": weights[: len(FEATURE_NAMES)].tolist(),
            "bootstrap_image_coefficients": bootstrap,
            "validation": validation,
            "position_bias": _position_summary(device_trials, protocol),
        }

    sessions = {str(row["session"]) for row in trials}
    participants = {str(row["participant"]) for row in trials}
    category_counts = Counter(
        str(stimuli[row["order"][row["chosen_index"]]]["studyCategory"])
        for row in trials
    )
    payload: dict[str, Any] = {
        "schema_version": ARTIFACT_SCHEMA,
        "model_version": "attention-first-look-general-v1-preview-1",
        "status": "research_preview",
        "trained_at": datetime.now(UTC).isoformat(),
        "study": {
            "study_version": str(source_map["studyVersion"]),
            "completed_participants": len(participants),
            "completed_sessions": len(sessions),
            "choice_trials": len(trials),
            "stimuli": len(stimuli),
            "selected_by_category": dict(sorted(category_counts.items())),
            "question": "Which thumbnail caught your attention first?",
            "target": "human_first_look_choice",
        },
        "feature_names": FEATURE_NAMES,
        "feature_mean": mean.tolist(),
        "feature_scale": scale.tolist(),
        "reference_features": standardized_matrix.tolist(),
        "reference_categories": [
            str(row["studyCategory"]) for row in stimuli.values()
        ],
        "category_order": category_order,
        "models": models,
        "training_contract": {
            "estimator": "l2_regularized_conditional_logit",
            "nuisance_controls": ["exact_grid_position", "broad_content_category"],
            "cross_validation": "five-fold fixed-grid holdout",
            "uncertainty": "participant-session bootstrap",
            "title_used": False,
            "channel_name_used": False,
            "ctr_used": False,
            "views_used": False,
            "quality_rubric_reweighted": False,
        },
        "sources": {
            "trials_csv": {
                "path": str(trials_path.relative_to(ROOT)),
                "sha256": _sha256(trials_path),
            },
            "source_map": {
                "path": str(source_map_path.relative_to(ROOT)),
                "sha256": _sha256(source_map_path),
            },
        },
        "limitation": (
            "This is an early association with first-look survey choices, not a "
            "prediction of CTR, views, video quality, or causal performance. "
            "Position was controlled during training, but the current sample is small."
        ),
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"Wrote {output_path.relative_to(ROOT)}.", flush=True)
    return payload


if __name__ == "__main__":
    train(_arguments())
