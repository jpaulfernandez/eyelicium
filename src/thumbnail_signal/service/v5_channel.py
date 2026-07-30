"""Optional self-comparison: how a draft sits against a creator's own uploads.

This is deliberately a separate route. The V5 scoring contract is image, title
and category, and adding a channel identifier to it would make the fixed review
non-reproducible from those three inputs. Nothing here feeds the score, the
category percentile, or the observations.

The panel answers a question the category reference cannot: a creator's regular
viewers recognise that channel by its packaging, so "does this look like mine?"
is a more concrete reference than "does this look like tech?".
"""

from __future__ import annotations

import threading
from functools import lru_cache
from typing import Any

import numpy as np

from thumbnail_signal.collect.statistics import fetch_statistics, get_api_key
from thumbnail_signal.collect.uploads import fetch_upload_ids
from thumbnail_signal.service import channel as v3_channel
from thumbnail_signal.v4.labels import select_long_form
from thumbnail_signal.v4.rubric import RubricEngine, RubricMeasurement
from thumbnail_signal.v4.semantics import cosine_similarity
from thumbnail_signal.v5.category import category_reference, midrank_percentile

# A creator's recent run is the useful reference. Going deeper mostly adds
# older work in a style they have already moved on from.
UPLOADS_SCANNED = 60
FILMSTRIP_LIMIT = 12
MINIMUM_COMPARABLE = 4

_scan_lock = threading.Lock()


@lru_cache(maxsize=1)
def _engine() -> RubricEngine:
    return RubricEngine()


def _measure_thumbnail(
    image: np.ndarray,
    title: str,
    niche: str,
    context_scores: dict[str, list[float]],
) -> RubricMeasurement:
    return _engine().measure(
        image,
        title,
        niche=niche,
        recent_channel_embeddings=[],
        context_scores=context_scores,
        band_reference="category",
    )


def _familiarity_percentile(
    draft_embedding: np.ndarray,
    recent_embeddings: list[np.ndarray],
) -> tuple[float, list[float]]:
    """Position a draft on a genuinely directional channel-similarity axis.

    Each recent upload is compared with the other recent uploads, excluding
    itself. The draft is then compared with that leave-one-out distribution.
    A higher percentile therefore always means "more like this channel", which
    matches the labels and marker direction shown in the report.
    """
    if len(recent_embeddings) < MINIMUM_COMPARABLE:
        raise ValueError("Not enough recent thumbnail embeddings.")

    recent_scores: list[float] = []
    for index, embedding in enumerate(recent_embeddings):
        others = [
            other
            for other_index, other in enumerate(recent_embeddings)
            if other_index != index
        ]
        recent_scores.append(
            float(np.mean([cosine_similarity(embedding, other) for other in others]))
        )

    draft_score = float(
        np.mean(
            [cosine_similarity(draft_embedding, recent) for recent in recent_embeddings]
        )
    )
    return midrank_percentile(draft_score, recent_scores), recent_scores


def channel_context(
    image_bgr: np.ndarray,
    title: str,
    category: str,
    identifier: str,
) -> dict[str, Any]:
    """Build the film strip and the self-comparison position."""
    api_key = get_api_key()
    if not api_key:
        raise v3_channel.ChannelUnavailable(
            "A YouTube API key is not configured on this server."
        )

    references = category_reference()
    resolution = references.resolve(category)
    context_scores = resolution.distributions
    niche = references.prompt_key(resolution.requested_category)

    with _scan_lock:
        channel = v3_channel.resolve_channel_id(identifier, api_key)
        if not channel.get("uploads_playlist"):
            raise v3_channel.ChannelUnavailable(
                "That channel has no public uploads playlist."
            )
        ids = fetch_upload_ids(
            channel["uploads_playlist"],
            api_key,
            limit=UPLOADS_SCANNED,
        )
        if not ids:
            raise v3_channel.ChannelUnavailable("That channel has no public uploads.")
        resolved = list(fetch_statistics(ids, api_key).values())

    recent = sorted(
        select_long_form(resolved),
        key=lambda video: str(video.get("published_at") or ""),
        reverse=True,
    )[:FILMSTRIP_LIMIT]
    if not recent:
        raise v3_channel.ChannelUnavailable(
            "That channel has no public long-form uploads to compare against."
        )

    strip: list[dict[str, Any]] = []
    recent_embeddings: list[np.ndarray] = []
    for video in recent:
        video_id = str(video.get("video_id") or "")
        if not video_id:
            continue
        thumbnail = v3_channel._fetch_thumbnail(video_id)
        entry: dict[str, Any] = {
            "video_id": video_id,
            "title": str(video.get("title") or ""),
            "thumbnail_url": (f"https://i.ytimg.com/vi/{video_id}/mqdefault.jpg"),
            "published_at": str(video.get("published_at") or ""),
            "measured": False,
        }
        if thumbnail is not None:
            measurement = _measure_thumbnail(
                thumbnail,
                str(video.get("title") or ""),
                niche,
                context_scores,
            )
            if measurement.semantic.image_embedding is not None:
                recent_embeddings.append(measurement.semantic.image_embedding)
                entry["measured"] = True
        strip.append(entry)

    draft_measurement = _measure_thumbnail(image_bgr, title, niche, context_scores)
    draft_embedding = draft_measurement.semantic.image_embedding
    if draft_embedding is None or len(recent_embeddings) < MINIMUM_COMPARABLE:
        return {
            "available": False,
            "reason": (
                "We could not measure enough of this channel's recent uploads "
                "for a fair comparison."
            ),
            "label": str(channel.get("title") or identifier),
            "counts": None,
            "state": "unknown",
            "sentence": None,
            "thumbnails": strip,
            "scoring_affected": False,
        }

    percentile, recent_scores = _familiarity_percentile(
        draft_embedding,
        recent_embeddings,
    )
    compared_uploads = len(recent_scores)
    less_familiar = round(compared_uploads * percentile / 100.0)
    # This axis is monotonic: low means visually fresh, high means familiar.
    unusual = percentile <= 25.0
    return {
        "available": True,
        "reason": None,
        "label": str(channel.get("title") or identifier),
        "counts": {
            "per_hundred_more_typical": round(100.0 - percentile),
            "per_hundred_less_typical": round(percentile),
            "percentile": round(float(percentile), 1),
        },
        "state": "unusual" if unusual else "typical",
        "sentence": (
            (
                "This thumbnail is at least as close to the channel's recent "
                "visual style as every upload we measured."
            )
            if less_familiar >= compared_uploads
            else (
                f"It looks more like the channel's recent visual style than "
                f"{less_familiar} of the last {compared_uploads} uploads we measured."
            )
        ),
        "compared_uploads": compared_uploads,
        "thumbnails": strip,
        "scoring_affected": False,
        "limitation": (
            "This compares your draft with your own recent work. It does not "
            "say which of them performed better."
        ),
    }
