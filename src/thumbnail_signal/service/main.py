"""FastAPI service for Thumbnail Signal review and research endpoints."""

import hashlib
import hmac
import logging
import os
import threading
import time
import uuid
from typing import NoReturn

import cv2
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

# isort: off
# Import this before any module that can load LightGBM, scikit-learn, or
# PyTorch. It prevents incompatible OpenMP worker pools in the API process.
from thumbnail_signal.service import runtime as runtime_settings
from thumbnail_signal.attention import (
    AttentionArtifactError,
    compare_candidates as compare_attention_candidates,
    model_status as attention_model_status,
    score_candidate as score_attention_candidate,
)
from thumbnail_signal.features import decode_image
from thumbnail_signal.service import channel as channel_analysis
from thumbnail_signal.service import jobs
from thumbnail_signal.service import v2 as v2_service
from thumbnail_signal.service import v3 as v3_service
from thumbnail_signal.service import v5 as v5_service
from thumbnail_signal.service import v5_channel as v5_channel_service
from thumbnail_signal.service import channel as v3_channel
from thumbnail_signal.service.predict import (
    compute_comparison,
    compute_score,
    get_channel_profile,
    release_state,
)
from thumbnail_signal.service.schemas import (
    AttentionCompareResponse,
    AttentionScoreResponse,
    CompareResponse,
    ErrorDetail,
    JobResponse,
    ProfileAcceptedResponse,
    ProfileRequest,
    ProfileResponse,
    ScoreResponse,
    V2AnalysisResponse,
    V2ProfileResponse,
    V2RankingResponse,
    V3AnalysisResponse,
    V5AnalysisResponse,
)
from thumbnail_signal.v4.inference import prediction_capability
from thumbnail_signal.v5.category import UnsupportedCategory, V5ArtifactError
# isort: on

app = FastAPI(
    title="Thumbnail Signal API",
    version="5.0.0",
    description=(
        "Research-backed thumbnail review with preserved legacy research routes"
    ),
)
app.state.ml_thread_limits = runtime_settings.ML_THREAD_LIMITS

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

SPACE_SHARED_SECRET = os.environ.get("SPACE_SHARED_SECRET", "dev_secret")
logger = logging.getLogger(__name__)

SIGNATURE_WINDOW_SECONDS = 300
# Nonces are retained for the full acceptance window; anything older can no
# longer be replayed because the timestamp check rejects it first.
_seen_nonces: dict[str, float] = {}
_nonce_lock = threading.Lock()


def _claim_nonce(nonce: str) -> bool:
    """Register a nonce, returning False if it was already used (§18.3).

    Without this, a captured request could be replayed verbatim for the whole
    five-minute signature window.
    """
    now = time.time()
    with _nonce_lock:
        expired = [
            n
            for n, seen in _seen_nonces.items()
            if now - seen > SIGNATURE_WINDOW_SECONDS
        ]
        for stale in expired:
            del _seen_nonces[stale]
        if nonce in _seen_nonces:
            return False
        _seen_nonces[nonce] = now
        return True


async def verify_hmac(request: Request):
    """Verify HMAC-SHA256 signature per Spec 18.3."""
    timestamp = request.headers.get("X-TS-Timestamp")
    nonce = request.headers.get("X-TS-Nonce")
    content_sha256 = request.headers.get("X-TS-Content-SHA256")
    client_hash = request.headers.get("X-TS-Client-Hash")
    signature = request.headers.get("X-TS-Signature")

    if (
        timestamp is None
        or nonce is None
        or content_sha256 is None
        or client_hash is None
        or signature is None
    ):
        _fail(401, "missing_signature_headers", "Required HMAC headers are missing")

    try:
        ts_float = float(timestamp)
    except ValueError:
        _fail(401, "invalid_timestamp", "X-TS-Timestamp is not a number")
        return

    if abs(time.time() - ts_float) > SIGNATURE_WINDOW_SECONDS:
        _fail(
            401, "timestamp_expired", "Request timestamp is outside the accepted window"
        )

    method = request.method
    path = request.url.path

    canonical_string = (
        f"{method}\n{path}\n{timestamp}\n{nonce}\n{content_sha256}\n{client_hash}"
    )
    expected_mac = hmac.new(
        SPACE_SHARED_SECRET.encode(), canonical_string.encode(), hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(expected_mac, signature):
        _fail(401, "signature_mismatch", "Request signature did not verify")

    # Claimed only after the signature verifies, so an unsigned request cannot
    # burn a nonce the legitimate client is about to use.
    if not _claim_nonce(nonce):
        _fail(401, "nonce_replayed", "This request nonce has already been used")

    return True


@app.exception_handler(HTTPException)
async def custom_http_exception_handler(request: Request, exc: HTTPException):
    detail = exc.detail
    if isinstance(detail, dict):
        code = detail.get("code", "http_error")
        message = detail.get("message", "")
        retryable = bool(detail.get("retryable", False))
    else:
        code, message, retryable = "http_error", str(detail), False
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "request_id": str(uuid.uuid4()),
                "retryable": retryable,
            }
        },
    )


# Spec 8.3: uploads are bounded and format-checked before any decode.
MAX_IMAGE_BYTES = 8 * 1024 * 1024
ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_TITLE_LENGTH = 100


def _fail(status: int, code: str, message: str, retryable: bool = False) -> NoReturn:
    """Typed error envelope; the generic http_error code was not actionable."""
    raise HTTPException(
        status_code=status,
        detail={"code": code, "message": message, "retryable": retryable},
    )


async def read_image(upload: UploadFile, field: str) -> bytes:
    """Validate and read an uploaded image, rejecting oversized or unusable files."""
    if upload.content_type not in ALLOWED_IMAGE_TYPES:
        _fail(
            415,
            "unsupported_media_type",
            f"{field} must be JPEG, PNG, or WebP (received {upload.content_type or 'unknown'})",
        )

    data = await upload.read()
    if not data:
        _fail(400, "empty_image", f"{field} was empty")
    if len(data) > MAX_IMAGE_BYTES:
        _fail(
            413,
            "image_too_large",
            f"{field} is {len(data) // 1024}KB; the limit is {MAX_IMAGE_BYTES // 1024}KB",
        )

    # Decode once here so a corrupt upload fails with a clear error rather than
    # surfacing as an unhandled exception inside feature extraction.
    try:
        decode_image(data)
    except (OSError, ValueError):
        _fail(400, "undecodable_image", f"{field} could not be decoded as an image")

    return data


def _validate_title(title: str, field: str) -> str:
    if not title or not title.strip():
        _fail(400, "missing_title", f"{field} is required")
    if len(title) > MAX_TITLE_LENGTH:
        _fail(
            400,
            "title_too_long",
            f"{field} is {len(title)} characters; the limit is {MAX_TITLE_LENGTH}",
        )
    return title


@app.get("/live")
def live_check():
    return {"status": "ok"}


@app.get("/ready")
def ready_check():
    """Readiness prioritizes the active V5 framework and discloses legacy state."""
    try:
        v5_contract = v5_service.version_contract()
        semantic_model = v5_service.semantic_model_status()
        framework_ready = bool(semantic_model["available"])
        framework_reason = (
            None if framework_ready else str(semantic_model.get("reason") or "")
        )
    except V5ArtifactError as exc:
        v5_contract = None
        semantic_model = {
            "available": False,
            "model_id": None,
            "revision": None,
            "reason": "The V5 framework is unavailable.",
        }
        framework_ready = False
        framework_reason = str(exc)
    legacy_state = release_state()
    v4_outputs = {
        output: prediction_capability(output)
        for output in (
            "relative_lift",
            "classification_probability",
            "performance_ranking",
        )
    }
    v4_ready = all(state["available"] for state in v4_outputs.values())
    return {
        "status": "ok" if framework_ready else "degraded",
        "framework_ready": framework_ready,
        "framework_version": (
            str(v5_contract["version"]) if v5_contract is not None else None
        ),
        "framework_reason": framework_reason,
        "semantic_model": semantic_model,
        "release_status": (
            "V5_FRAMEWORK_ACTIVE" if framework_ready else "V5_FRAMEWORK_UNAVAILABLE"
        ),
        "experimental_model": (
            v5_contract.get("experimental_model")
            if v5_contract is not None
            else {
                "available": False,
                "status": "unavailable",
                "reason": "The V5 framework is unavailable.",
            }
        ),
        "attention_model": attention_model_status(),
        # Preserved compatibility fields for the archived prediction routes.
        "model_loaded": v4_ready or legacy_state["model_loaded"],
        "legacy_prediction": {
            "release_status": (
                "V4_PREDICTIVE" if v4_ready else legacy_state["release_status"]
            ),
            "v4_outputs": {
                output: bool(state["available"]) for output, state in v4_outputs.items()
            },
        },
    }


@app.get("/v1/version")
def version():
    state = release_state()
    return {
        "version": "3.2.0",
        "model_version": state["model_version"],
        "release_status": state["release_status"],
        "candidate_scoring_enabled": state["candidate_scoring_enabled"],
        "pairwise_compare_enabled": state["pairwise_compare_enabled"],
        # Lets the UI distinguish "the model earned this" from "someone
        # switched it on manually", which must never look the same.
        "gate_override": state.get("gate_override", False),
        "override_notice": state.get("override_notice"),
        "gates_actually_passed": state.get("gates_actually_passed", False),
        "macro_channel_auc": state.get("macro_channel_auc"),
        "macro_channel_auc_ci95": state.get("macro_channel_auc_ci95"),
    }


@app.get("/v1/attention/version")
def attention_version():
    """Disclose whether the human first-look research model is packaged."""
    return attention_model_status()


@app.post(
    "/v1/attention/score",
    response_model=AttentionScoreResponse,
    dependencies=[Depends(verify_hmac)],
)
async def score_attention(
    image: UploadFile = File(...),  # noqa: B008
    category: str = Form("general"),
):
    """Score image-only first-look signal; titles and performance are excluded."""
    data = await read_image(image, "image")
    decoded = decode_image(data)
    try:
        result = await run_in_threadpool(
            score_attention_candidate,
            decoded,
            category,
        )
    except AttentionArtifactError as exc:
        _fail(503, "attention_artifact_unavailable", str(exc), retryable=True)
    return AttentionScoreResponse(**result)


@app.post(
    "/v1/attention/compare",
    response_model=AttentionCompareResponse,
    dependencies=[Depends(verify_hmac)],
)
async def compare_attention(
    image_a: UploadFile = File(...),  # noqa: B008
    image_b: UploadFile = File(...),  # noqa: B008
    category: str = Form("general"),
):
    """Compare two image-only first-look signals under one category."""
    decoded_a = decode_image(await read_image(image_a, "image_a"))
    decoded_b = decode_image(await read_image(image_b, "image_b"))
    try:
        result = await run_in_threadpool(
            compare_attention_candidates,
            decoded_a,
            decoded_b,
            category,
        )
    except AttentionArtifactError as exc:
        _fail(503, "attention_artifact_unavailable", str(exc), retryable=True)
    return AttentionCompareResponse(**result)


@app.post(
    "/v1/profiles",
    response_model=ProfileAcceptedResponse,
    status_code=202,
    dependencies=[Depends(verify_hmac)],
)
def create_profile(req: ProfileRequest):
    """Queue a channel scan and return immediately (§19.2).

    A scan fetches up to 120 uploads, their statistics, and ~48 thumbnails, so
    it runs in the background rather than holding the request open. Polling
    /v1/jobs/{id} reports progress; the result lands in the channel cache that
    /v1/profiles/{channel_id} reads.
    """
    job_id = jobs.submit(req.channel, force_refresh=req.force_refresh)
    snapshot = jobs.get(job_id)
    if snapshot is None:
        _fail(500, "job_submission_failed", "The channel scan was not queued")
    return ProfileAcceptedResponse(
        job_id=job_id,
        state=snapshot["state"],
        queue_position=snapshot["queue_position"],
        profile_cache_key=f"cache_{req.channel}",
    )


@app.get(
    "/v1/jobs/{job_id}", response_model=JobResponse, dependencies=[Depends(verify_hmac)]
)
def get_job(job_id: str):
    snapshot = jobs.get(job_id)
    if snapshot is None:
        _fail(404, "job_not_found", "No job with that id; it may have expired")
    error = None
    if snapshot["error"]:
        error = ErrorDetail(
            code=snapshot["error"]["code"],
            message=snapshot["error"]["message"],
            request_id=job_id,
            retryable=snapshot["error"]["retryable"],
        )
    return JobResponse(
        job_id=job_id,
        state=snapshot["state"],
        step=snapshot["step"],
        completed=snapshot["completed"],
        total=snapshot["total"],
        queue_position=snapshot["queue_position"],
        result_url=snapshot["result_url"],
        error=error,
    )


@app.get(
    "/v1/profiles/{channel_id}",
    response_model=ProfileResponse,
    dependencies=[Depends(verify_hmac)],
)
def get_profile(channel_id: str):
    try:
        return ProfileResponse(**get_channel_profile(channel_id))
    except channel_analysis.ChannelNotFound as exc:
        _fail(404, "channel_not_found", str(exc))
    except channel_analysis.ChannelUnavailable as exc:
        # The channel exists but cannot support a diagnostic scan (§17.5).
        _fail(422, "channel_ineligible", str(exc))


@app.post(
    "/v1/scores", response_model=ScoreResponse, dependencies=[Depends(verify_hmac)]
)
async def score_candidate(
    image: UploadFile = File(...),  # noqa: B008
    title: str = Form(...),
    channel_id: str = Form(...),
    profile_version: str = Form(""),
):
    _validate_title(title, "title")
    data = await read_image(image, "image")
    result = compute_score(data, title, channel_id, profile_version=profile_version)
    return ScoreResponse(**result)


@app.post(
    "/v1/comparisons",
    response_model=CompareResponse,
    dependencies=[Depends(verify_hmac)],
)
async def compare_candidates(
    image_a: UploadFile = File(...),  # noqa: B008
    title_a: str = Form(...),
    image_b: UploadFile = File(...),  # noqa: B008
    title_b: str = Form(...),
    channel_id: str = Form(""),
    profile_version: str = Form(""),
):
    _validate_title(title_a, "title_a")
    _validate_title(title_b, "title_b")
    data_a = await read_image(image_a, "image_a")
    data_b = await read_image(image_b, "image_b")
    result = compute_comparison(data_a, title_a, data_b, title_b, channel_id)
    return CompareResponse(**result)


@app.get(
    "/v2/profiles/{channel_id}",
    response_model=V2ProfileResponse,
    dependencies=[Depends(verify_hmac)],
)
def get_profile_v2(channel_id: str):
    """Latest 40 long-form uploads with observed v4 outcomes and rubric context."""
    try:
        return V2ProfileResponse(**v2_service.public_profile(channel_id))
    except channel_analysis.ChannelNotFound as exc:
        _fail(404, "channel_not_found", str(exc))
    except channel_analysis.ChannelUnavailable as exc:
        _fail(422, "channel_ineligible", str(exc))


@app.post(
    "/v2/analyses",
    response_model=V2AnalysisResponse,
    response_model_exclude_none=True,
    dependencies=[Depends(verify_hmac)],
)
async def analyse_thumbnail_v2(
    image: UploadFile = File(...),  # noqa: B008
    title: str = Form(...),
    channel: str = Form(...),
    niche: str | None = Form(None),
):
    """Measure one thumbnail without storing it or implying performance."""
    _validate_title(title, "title")
    data = await read_image(image, "image")
    decoded = decode_image(data)
    result = await run_in_threadpool(
        v2_service.analyse_candidate,
        decoded,
        title,
        channel,
        niche=niche,
    )
    return V2AnalysisResponse(**result)


@app.post(
    "/v2/rankings",
    response_model=V2RankingResponse,
    response_model_exclude_none=True,
    dependencies=[Depends(verify_hmac)],
)
async def rank_thumbnails_v2(
    images: list[UploadFile] = File(...),  # noqa: B008
    title: str = Form(...),
    channel: str = Form(...),
    niche: str | None = Form(None),
):
    """Compare two or three thumbnails under one shared title and channel."""
    _validate_title(title, "title")
    if len(images) not in {2, 3}:
        _fail(
            400,
            "invalid_candidate_count",
            "Rankings require exactly two or three images.",
        )
    decoded = [
        decode_image(await read_image(upload, f"images[{index}]"))
        for index, upload in enumerate(images)
    ]
    result = await run_in_threadpool(
        v2_service.rank_candidates,
        decoded,
        title,
        channel,
        niche=niche,
    )
    return V2RankingResponse(**result)


@app.post(
    "/v3/analyses",
    response_model=V3AnalysisResponse,
    dependencies=[Depends(verify_hmac)],
)
async def analyse_thumbnail_v3(
    image: UploadFile = File(...),  # noqa: B008
    title: str = Form(...),
    category: str = Form(...),
    channel: str | None = Form(None),
):
    """Run the additive V5 category review without retaining the upload."""
    _validate_title(title, "title")
    data = await read_image(image, "image")
    decoded = decode_image(data)
    try:
        result = await run_in_threadpool(
            v3_service.analyse_candidate,
            decoded,
            title,
            category,
            channel=channel,
        )
    except UnsupportedCategory as exc:
        _fail(400, "invalid_category", str(exc))
    except V5ArtifactError as exc:
        _fail(503, "v5_artifact_unavailable", str(exc), retryable=True)
    except cv2.error:
        logger.exception("OpenCV could not complete the V3 thumbnail review")
        _fail(
            503,
            "visual_measurement_unavailable",
            "A visual detector could not complete the review. Please retry.",
            retryable=True,
        )
    return V3AnalysisResponse(**result)


@app.get("/v5/version")
def version_v5():
    """Return the locked, performance-free V5 execution contract."""
    try:
        return v5_service.version_contract()
    except V5ArtifactError as exc:
        _fail(503, "v5_artifact_unavailable", str(exc), retryable=True)


@app.post(
    "/v5/analyses",
    response_model=V5AnalysisResponse,
    dependencies=[Depends(verify_hmac)],
)
async def analyse_thumbnail_v5(
    image: UploadFile = File(...),  # noqa: B008
    title: str = Form(...),
    category: str = Form(...),
):
    """Apply the fixed V5 rubric and the separate experimental model check."""
    _validate_title(title, "title")
    data = await read_image(image, "image")
    decoded = decode_image(data)
    try:
        result = await run_in_threadpool(
            v5_service.analyse_candidate,
            decoded,
            title,
            category,
        )
    except UnsupportedCategory as exc:
        _fail(400, "invalid_category", str(exc))
    except V5ArtifactError as exc:
        _fail(503, "v5_artifact_unavailable", str(exc), retryable=True)
    except cv2.error:
        logger.exception("OpenCV could not complete the V5 thumbnail review")
        _fail(
            503,
            "visual_measurement_unavailable",
            "A visual detector could not complete the review. Please retry.",
            retryable=True,
        )
    return V5AnalysisResponse(**result)


@app.post("/v5/channel-context", dependencies=[Depends(verify_hmac)])
async def channel_context_v5(
    image: UploadFile = File(...),  # noqa: B008
    title: str = Form(...),
    category: str = Form(...),
    channel: str = Form(...),
):
    """Optional self-comparison against a creator's own recent uploads.

    Separate from /v5/analyses on purpose: the fixed review must stay
    reproducible from image, title and category alone, so a channel identifier
    can never reach it.
    """
    _validate_title(title, "title")
    if not channel.strip():
        _fail(400, "invalid_channel", "Enter a channel link, handle, or ID.")
    data = await read_image(image, "image")
    decoded = decode_image(data)
    try:
        result = await run_in_threadpool(
            v5_channel_service.channel_context,
            decoded,
            title,
            category,
            channel.strip(),
        )
    except UnsupportedCategory as exc:
        _fail(400, "invalid_category", str(exc))
    except v3_channel.ChannelUnavailable as exc:
        _fail(404, "channel_unavailable", str(exc))
    except V5ArtifactError as exc:
        _fail(503, "v5_artifact_unavailable", str(exc), retryable=True)
    except cv2.error:
        logger.exception("OpenCV could not complete the V5 channel comparison")
        _fail(
            503,
            "visual_measurement_unavailable",
            "A visual detector could not complete the channel comparison. Please retry.",
            retryable=True,
        )
    return result
