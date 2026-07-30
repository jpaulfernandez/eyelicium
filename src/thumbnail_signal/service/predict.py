"""Candidate scoring and comparison backed by the trained model.

This module previously derived every score from a SHA-256 hash of the title and
never decoded the uploaded image. It now loads the fitted bundle, extracts the
same features used at training time from the actual image bytes, and honours
the release gates recorded alongside the weights.

Release behaviour follows spec §1.4. The current bundle fails G6 (macro channel
AUC 0.5486 against a 0.58 threshold), so candidate scoring and pairwise
comparison are disabled and both endpoints return honest abstentions with the
diagnostic measurements that remain valid. If a future bundle passes G6, the
same code path serves predictions without further changes.
"""

from __future__ import annotations

import threading
from typing import Any, cast

import numpy as np

from thumbnail_signal.features import decode_image, extract_features
from thumbnail_signal.model.bundle import DEFAULT_BUNDLE_PATH, ScorerBundle
from thumbnail_signal.service import channel as channel_analysis
from thumbnail_signal.service import vocabulary

_bundle: ScorerBundle | None = None
_bundle_error: str | None = None
_bundle_lock = threading.Lock()


def gate_override_active() -> bool:
    """Compatibility hook retained for v1 callers; failed gates cannot be bypassed."""
    return False


PREDICTIVE_CAVEAT = (
    "Based on view-count patterns, not click-through rate or causal effect."
)
DIAGNOSTIC_CAVEAT = (
    "The predictive release gate did not pass, so no performance prediction is "
    "made for this thumbnail. The measurements below describe the image itself "
    "and how this channel's stronger uploads have historically looked."
)


def get_bundle() -> ScorerBundle | None:
    """Load the model bundle once, tolerating its absence.

    A missing bundle must not take the service down: the diagnostic branch
    depends only on observed channel history, so /v1/profiles keeps working
    and the scoring endpoints report why they cannot answer.
    """
    global _bundle, _bundle_error
    if _bundle is not None or _bundle_error is not None:
        return _bundle

    with _bundle_lock:
        if _bundle is None and _bundle_error is None:
            try:
                _bundle = ScorerBundle.load(DEFAULT_BUNDLE_PATH)
            except FileNotFoundError:
                _bundle_error = (
                    f"No model bundle at {DEFAULT_BUNDLE_PATH}. "
                    "Run scripts/train_model.py."
                )
            # Deserialisation can surface library-specific exceptions. This is
            # an availability boundary: retain the error for the gated response
            # instead of taking diagnostic-only endpoints down.
            except Exception as exc:  # noqa: BLE001
                _bundle_error = f"Model bundle failed to load: {exc}"
    return _bundle


def release_state() -> dict[str, Any]:
    """Current release mode, derived from the bundle's recorded gate results."""
    bundle = get_bundle()
    if bundle is None:
        return {
            "model_loaded": False,
            "model_version": "unavailable",
            "release_status": "MODEL_UNAVAILABLE",
            "candidate_scoring_enabled": False,
            "pairwise_compare_enabled": False,
            "detail": _bundle_error,
        }

    metadata = bundle.metadata
    earned_scoring = bool(metadata.get("candidate_scoring_enabled"))
    earned_compare = bool(metadata.get("pairwise_compare_enabled"))
    status = metadata.get("release_status", "UNKNOWN")

    return {
        "model_loaded": True,
        "model_version": bundle.model_version,
        "release_status": status,
        "candidate_scoring_enabled": earned_scoring,
        "pairwise_compare_enabled": earned_compare,
        "gate_override": False,
        "override_notice": None,
        "gates_actually_passed": earned_scoring,
        "macro_channel_auc": metadata.get("macro_channel_auc"),
        "macro_channel_auc_ci95": metadata.get("macro_channel_auc_ci95"),
        "trained_at": metadata.get("trained_at"),
    }


# --------------------------------------------------------------------------
# Candidate scoring
# --------------------------------------------------------------------------


def compute_score(
    image_bytes: bytes,
    title: str,
    channel_id: str,
    *,
    profile_version: str | None = None,
) -> dict[str, Any]:
    """Measure a candidate thumbnail and place it if the release gate allows."""
    image = decode_image(image_bytes)
    features = extract_features(image, title)

    state = release_state()
    profile = _safe_channel_analysis(channel_id)

    window = (
        profile["window"] if profile else {"from": "", "to": "", "eligible_videos": 0}
    )
    resolved_profile_version = (
        profile["profile_version"] if profile else (profile_version or "unavailable")
    )

    detected = _detected(features)

    if not state["candidate_scoring_enabled"]:
        strengths, weaknesses = _channel_factors(features, profile)
        return {
            "mode": "diagnostic",
            "position": None,
            "confidence": "none",
            "observations": _diagnostic_observations(features, profile),
            "strengths": strengths,
            "weaknesses": weaknesses,
            "factor_basis": "channel_history",
            "detected": detected,
            "abstain": True,
            "abstain_reason": _abstain_reason(state),
            "gate_override": False,
            "override_notice": None,
            "model_version": state["model_version"],
            "profile_version": resolved_profile_version,
            "window": window,
            "caveat": DIAGNOSTIC_CAVEAT,
        }

    bundle = get_bundle()
    assert bundle is not None
    score = bundle.score_features(features)
    position, confidence = _position_against_channel(score, profile, bundle)

    # Prefer the model's own attribution when scoring is live: it explains the
    # number actually shown. Fall back to channel history for tree models,
    # which have no per-feature contribution to read off.
    strengths, weaknesses = _model_factors(features, bundle)
    basis = "model_contribution"
    if not strengths and not weaknesses:
        strengths, weaknesses = _channel_factors(features, profile)
        basis = "channel_history"

    return {
        "mode": "predictive",
        "position": position,
        "confidence": confidence,
        "observations": _diagnostic_observations(features, profile),
        "strengths": strengths,
        "weaknesses": weaknesses,
        "factor_basis": basis,
        "detected": detected,
        "abstain": position is None,
        "abstain_reason": None if position else "Channel baseline unavailable",
        "gate_override": state.get("gate_override", False),
        "override_notice": state.get("override_notice"),
        "model_version": state["model_version"],
        "profile_version": resolved_profile_version,
        "window": window,
        "caveat": PREDICTIVE_CAVEAT,
    }


def _position_against_channel(
    score: float, profile: dict[str, Any] | None, bundle: ScorerBundle
):
    """Place a candidate score on the channel's own scored lineup."""
    if not profile or not profile.get("measured"):
        return None, "none"

    baseline = np.array(
        [bundle.score_features(v["features"]) for v in profile["measured"]]
    )
    below = int((baseline < score).sum())
    ruler_size = len(baseline)
    percentile = 100.0 * below / max(ruler_size, 1)

    # Interval width reflects how tightly the channel's own scores cluster; a
    # flat channel cannot separate candidates no matter how good the model is.
    spread = float(np.std(baseline))
    half_width = float(np.clip(6.0 + 40.0 * spread, 4.0, 25.0))
    interval = (
        int(max(0.0, percentile - half_width)),
        int(min(100.0, percentile + half_width)),
    )

    if half_width <= 8:
        confidence = "high"
    elif half_width <= 15:
        confidence = "moderate"
    else:
        confidence = "low"

    return (
        {
            "below": below,
            "ruler_size": ruler_size,
            "percentile_interval": interval,
            "text": (
                f"Estimated to land above {below} of the {ruler_size} recent uploads "
                "measured on this channel."
            ),
        },
        confidence,
    )


# --------------------------------------------------------------------------
# Comparison
# --------------------------------------------------------------------------


def compute_comparison(
    image_a: bytes,
    title_a: str,
    image_b: bytes,
    title_b: str,
    channel_id: str = "",
) -> dict[str, Any]:
    """Compare two candidates, or explain why comparison is unavailable.

    Spec §14.10: when G9 fails, /compare returns ``too_close`` for every
    request and states that comparison is unavailable. It still measures both
    images so the caller can show the descriptive differences.
    """
    features_a = extract_features(decode_image(image_a), title_a)
    features_b = extract_features(decode_image(image_b), title_b)
    state = release_state()

    if not state["pairwise_compare_enabled"]:
        return {
            "verdict": "too_close",
            "pairwise_preference_probability": None,
            "threshold": 0.60,
            "abstain": True,
            "abstain_reason": _abstain_reason(state),
            "detected_a": _detected(features_a),
            "detected_b": _detected(features_b),
            "differences": _differences(features_a, features_b),
            "a_advantages": [],
            "b_advantages": [],
            "gate_override": False,
            "override_notice": None,
            "model_version": state["model_version"],
            "caveat": DIAGNOSTIC_CAVEAT,
        }

    bundle = get_bundle()
    assert bundle is not None
    score_a = bundle.score_features(features_a)
    score_b = bundle.score_features(features_b)

    # Two calibrated probabilities of out-performing the same channel baseline
    # combine into a preference via their odds ratio.
    odds_a = score_a / max(1.0 - score_a, 1e-6)
    odds_b = score_b / max(1.0 - score_b, 1e-6)
    preference_a = float(odds_a / (odds_a + odds_b))

    verdict = "too_close"
    if preference_a >= 0.60:
        verdict = "a"
    elif preference_a <= 0.40:
        verdict = "b"

    a_advantages, b_advantages = _comparison_advantages(features_a, features_b, bundle)

    return {
        "verdict": verdict,
        "pairwise_preference_probability": round(preference_a, 3),
        "threshold": 0.60,
        "abstain": verdict == "too_close",
        "abstain_reason": None,
        "detected_a": _detected(features_a),
        "detected_b": _detected(features_b),
        "differences": _differences(features_a, features_b),
        "a_advantages": a_advantages,
        "b_advantages": b_advantages,
        "gate_override": state.get("gate_override", False),
        "override_notice": state.get("override_notice"),
        "model_version": state["model_version"],
        "caveat": "A model preference, not a guarantee of video performance.",
    }


def _comparison_advantages(
    features_a: dict[str, float], features_b: dict[str, float], bundle: ScorerBundle
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Which measurements favour A and which favour B, and by how much.

    The difference of the two candidates' per-feature contributions is exactly
    what separated their scores, so these lists add up to the verdict rather
    than sitting alongside it as commentary.
    """
    contributions_a = bundle.feature_contributions(features_a)
    contributions_b = bundle.feature_contributions(features_b)
    if not contributions_a or not contributions_b:
        return [], []

    deltas = {
        name: contributions_a[name] - contributions_b[name] for name in contributions_a
    }
    ranked = sorted(deltas.items(), key=lambda kv: -abs(kv[1]))

    favours_a: list[dict[str, Any]] = []
    favours_b: list[dict[str, Any]] = []

    for name, delta in ranked:
        if abs(delta) < 0.02:
            continue
        winner = "A" if delta > 0 else "B"
        winner_value = features_a[name] if delta > 0 else features_b[name]
        loser_value = features_b[name] if delta > 0 else features_a[name]
        entry = {
            "feature": name,
            "label": vocabulary.label(name),
            "a_value": vocabulary.display_value(name, features_a[name]),
            "b_value": vocabulary.display_value(name, features_b[name]),
            "impact": round(abs(float(delta)), 4),
            "detail": vocabulary.advantage_sentence(
                name, winner, winner_value > loser_value
            ),
        }
        if delta > 0 and len(favours_a) < 4:
            favours_a.append(entry)
        elif delta < 0 and len(favours_b) < 4:
            favours_b.append(entry)

    return favours_a, favours_b


# --------------------------------------------------------------------------
# Channel profile
# --------------------------------------------------------------------------


def get_channel_profile(
    channel_id: str, *, force_refresh: bool = False
) -> dict[str, Any]:
    """Observed performance lineup for a channel (diagnostic branch)."""
    analysis = channel_analysis.analyse_channel(channel_id, force_refresh=force_refresh)
    state = release_state()

    # Highest-performing first, so the lineup reads top-down in the UI.
    measured = list(reversed(analysis["measured"]))
    baseline_thumbnails = [
        {
            "id": video["video_id"],
            "url": f"https://i.ytimg.com/vi/{video['video_id']}/mqdefault.jpg",
            "score": float(video["observed_percentile"]),
            "title": video.get("title") or "",
            "youtubeUrl": f"https://www.youtube.com/watch?v={video['video_id']}",
            "views": video.get("view_count"),
            "published_at": video.get("published_at"),
        }
        for video in measured
    ]

    return {
        "channel_id": analysis["channel"]["channel_id"],
        "channel_title": analysis["channel"].get("title"),
        "subscriber_count": analysis["channel"].get("subscriber_count"),
        "profile_version": analysis["profile_version"],
        "baseline_thumbnails": baseline_thumbnails,
        # Scores here are measured performance, not model output — the label is
        # what keeps the UI from presenting them as predictions.
        "score_basis": "observed_age_adjusted_percentile",
        "eligible_videos": analysis["eligible_videos"],
        "scanned_videos": analysis["scanned_videos"],
        "window": analysis["window"],
        "dispersion": analysis["dispersion"],
        "lift_table": analysis["lift_table"],
        "release": state,
    }


# --------------------------------------------------------------------------
# Presentation helpers
# --------------------------------------------------------------------------


def _safe_channel_analysis(channel_id: str) -> dict[str, Any] | None:
    """Channel context is a nice-to-have for scoring; never fail the request."""
    if not channel_id:
        return None
    try:
        return channel_analysis.analyse_channel(channel_id)
    except (channel_analysis.ChannelNotFound, channel_analysis.ChannelUnavailable):
        return None
    # Channel context is explicitly best-effort and is never allowed to turn a
    # deterministic thumbnail measurement into a server error.
    except Exception:  # noqa: BLE001
        return None


def _model_factors(
    features: dict[str, float], bundle: ScorerBundle
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Split the model's own per-feature contributions into helping and hurting.

    For the linear model each contribution is an exact term of the log-odds, so
    "this helped" is a statement about the arithmetic rather than a guess.
    Contributions are measured against an average video, which is what makes
    "higher than typical" the right reading.
    """
    contributions = bundle.feature_contributions(features)
    if not contributions:
        return [], []

    # Below this the term rounds to nothing on the score and would be noise
    # dressed up as an explanation.
    threshold = 0.02
    ranked = sorted(contributions.items(), key=lambda kv: -abs(kv[1]))

    strengths: list[dict[str, Any]] = []
    weaknesses: list[dict[str, Any]] = []

    for name, contribution in ranked:
        if abs(contribution) < threshold:
            continue
        # The coefficient sign alone does not say whether the value is high or
        # low; a negative coefficient with a below-average value still helps.
        coefficient = bundle.estimator.coef_[0][bundle.feature_names.index(name)]
        is_higher = (contribution > 0) == (coefficient > 0)
        entry = {
            "feature": name,
            "label": vocabulary.label(name),
            "value": round(float(features[name]), 4),
            "display_value": vocabulary.display_value(name, features[name]),
            "impact": round(abs(float(contribution)), 4),
            "detail": vocabulary.candidate_sentence(name, is_higher, contribution > 0),
        }
        if contribution > 0 and len(strengths) < 4:
            strengths.append(entry)
        elif contribution < 0 and len(weaknesses) < 4:
            weaknesses.append(entry)

    return strengths, weaknesses


def _channel_factors(
    features: dict[str, float], profile: dict[str, Any] | None
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Split against the channel's own history instead of the model.

    Only lift-table rows whose bootstrap interval excluded zero are used, so a
    measurement that does not actually separate this channel's stronger and
    weaker uploads never becomes a "strength" or a "weakness".
    """
    if not profile or not profile.get("lift_table"):
        return [], []

    strengths: list[dict[str, Any]] = []
    weaknesses: list[dict[str, Any]] = []

    for row in profile["lift_table"]:
        if not row["separates"]:
            continue
        name = row["feature"]
        value = features.get(name)
        if value is None:
            continue

        aligned = _matches_direction(value, row)
        higher_is_better = row["difference"] > 0
        entry = {
            "feature": name,
            "label": vocabulary.label(name),
            "value": round(float(value), 4),
            "display_value": vocabulary.display_value(name, value),
            "impact": round(abs(float(row["difference"])), 4),
            "channel_top_median": row["top_median"],
            "channel_bottom_median": row["bottom_median"],
            "detail": (
                f"This channel's stronger uploads tend to have "
                f"{vocabulary.describe_direction(name, higher_is_better)}. "
                f"This candidate is {'in line with' if aligned else 'counter to'} that."
            ),
        }
        if aligned and len(strengths) < 4:
            strengths.append(entry)
        elif not aligned and len(weaknesses) < 4:
            weaknesses.append(entry)

    return strengths, weaknesses


def _detected(features: dict[str, float]) -> dict[str, Any]:
    """Measurements of the submitted image, in units a creator can act on."""
    return {
        "text_coverage_pct": round(features["text_area_frac"] * 100, 1),
        "skin_area_pct": round(features["skin_area_frac"] * 100, 1),
        "largest_face_like_region_pct": round(
            features["largest_skin_blob_frac"] * 100, 1
        ),
        "brightness_pct": round(features["brightness_mean"] * 100, 1),
        "contrast": round(features["contrast_rms"], 3),
        "colorfulness": round(features["colorfulness"], 3),
        "edge_density_pct": round(features["edge_density"] * 100, 1),
        "dominant_color_share_pct": round(features["dominant_color_frac"] * 100, 1),
        "title_characters": round(features["title_length"] * 120),
        "title_caps_pct": round(features["title_caps_ratio"] * 100, 1),
    }


def _diagnostic_observations(
    features: dict[str, float], profile: dict[str, Any] | None
) -> list[str]:
    """Compare the candidate to the channel's own stronger uploads.

    Only features whose top/bottom difference cleared its bootstrap interval
    are mentioned, so the copy never reports a distinction the channel's own
    history does not actually support.
    """
    observations: list[str] = []

    if not profile or not profile.get("lift_table"):
        observations.append(
            "No channel history was available, so these measurements are not "
            "compared against a baseline."
        )
        return observations

    for row in profile["lift_table"]:
        if not row["separates"] or len(observations) >= 4:
            continue
        name = row["feature"]
        candidate_value = features.get(name)
        if candidate_value is None:
            continue

        label = _FEATURE_LABELS.get(name, name)
        direction = "more" if row["difference"] > 0 else "less"
        toward = (
            "in line with" if _matches_direction(candidate_value, row) else "counter to"
        )
        observations.append(
            f"This channel's stronger uploads tend to have {direction} {label}. "
            f"This candidate is {toward} that pattern."
        )

    if not observations:
        observations.append(
            "None of the measured features separate this channel's stronger and "
            "weaker uploads by a clear margin, so there is no reliable pattern "
            "to compare this candidate against."
        )
    return observations


def _matches_direction(value: float, row: dict[str, Any]) -> bool:
    midpoint = (row["top_median"] + row["bottom_median"]) / 2.0
    return (value > midpoint) == (row["difference"] > 0)


def _differences(a: dict[str, float], b: dict[str, float]) -> list[dict[str, Any]]:
    """Largest measurable differences between two candidates."""
    rows = []
    for name in channel_analysis.EXPLANATION_FEATURES:
        delta = a[name] - b[name]
        rows.append(
            {
                "feature": name,
                "label": _FEATURE_LABELS.get(name, name),
                "a": round(a[name], 4),
                "b": round(b[name], 4),
                "difference": round(delta, 4),
            }
        )
    rows.sort(key=lambda row: -abs(cast(float, row["difference"])))
    return rows[:5]


def _abstain_reason(state: dict[str, Any]) -> str:
    if not state["model_loaded"]:
        return state.get("detail") or "The scoring model is not available."
    auc = state.get("macro_channel_auc")
    interval = state.get("macro_channel_auc_ci95")
    if auc is None:
        return "The predictive release gate did not pass."
    if not isinstance(interval, (list, tuple)) or len(interval) != 2:
        return (
            "The predictive release gate did not pass, and its confidence "
            "interval is unavailable."
        )
    lower, upper = float(interval[0]), float(interval[1])
    return (
        f"The predictive release gate did not pass: the model ranks a channel's "
        f"own uploads correctly {auc:.1%} of the time "
        f"(95% CI {lower:.1%}-{upper:.1%}), short of the 58% required "
        "to publish predictions. It is better than chance but too weak to call "
        "one thumbnail over another."
    )


_FEATURE_LABELS = {
    "brightness_mean": "overall brightness",
    "contrast_rms": "contrast",
    "saturation_mean": "colour saturation",
    "colorfulness": "colour variety",
    "edge_density": "visual detail",
    "text_area_frac": "on-image text",
    "largest_skin_blob_frac": "a large face or skin area",
    "dominant_color_frac": "one dominant colour",
    "warm_hue_frac": "warm colours",
    "title_length": "longer titles",
    "title_caps_ratio": "capitalised text in the title",
    "title_digit_count": "numbers in the title",
}
