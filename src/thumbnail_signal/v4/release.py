"""Defensive release-state reader for independently gated v4 outputs."""

from __future__ import annotations

from typing import Any

from thumbnail_signal.v4.config import load_json

VALID_OUTPUTS = {
    "relative_lift",
    "classification_probability",
    "performance_ranking",
}


def release_artifact() -> dict[str, Any]:
    return load_json("artifacts/v4/release.json")


def output_state(output: str) -> dict[str, Any]:
    if output not in VALID_OUTPUTS:
        raise ValueError(f"Unknown v4 output: {output}")
    artifact = release_artifact()
    primary = artifact.get("regimes", {}).get("entire_channels_held_out", {})
    secondary = artifact.get("regimes", {}).get("rolling_chronological", {})
    declared = artifact.get("outputs", {}).get(output, {})
    inference_bundle = artifact.get("inference_bundle", {})

    regimes_pass = bool(primary.get("passed")) and bool(secondary.get("passed"))
    bundle_published = bool(inference_bundle.get("published"))
    available = bool(declared.get("available")) and regimes_pass and bundle_published
    if available:
        return {
            "available": True,
            "output": output,
            "release_artifact": "artifacts/v4/release.json",
        }
    reason = declared.get("reason")
    if regimes_pass and not bundle_published:
        reason = inference_bundle.get("reason") or (
            "A versioned v4 inference bundle has not been published."
        )
    if not regimes_pass:
        reasons = [
            str(regime.get("reason"))
            for regime in (primary, secondary)
            if not regime.get("passed") and regime.get("reason")
        ]
        if reasons:
            reason = " ".join(dict.fromkeys(reasons))
    return {
        "available": False,
        "output": output,
        "reason": reason or "The required v4 release gates did not pass.",
        "release_artifact": "artifacts/v4/release.json",
    }


def unavailable_prediction(output: str = "relative_lift") -> dict[str, Any]:
    """Return no probability, lift, class, recommendation, or ranking fields."""
    state = output_state(output)
    if not state["available"]:
        return state
    return withheld_prediction(
        output,
        "A released v4 model exists, but inference was not run for this response.",
    )


def withheld_prediction(output: str, reason: str) -> dict[str, Any]:
    """Build an explicitly unavailable output without leaking prediction fields."""
    if output not in VALID_OUTPUTS:
        raise ValueError(f"Unknown v4 output: {output}")
    return {
        "available": False,
        "output": output,
        "reason": reason,
        "release_artifact": "artifacts/v4/release.json",
    }
