"""In-process job queue for channel scans (spec §19.2).

A channel scan makes ~5 API calls and downloads ~48 thumbnails, which is far
too slow to hold an HTTP request open for. Clients POST /v1/profiles, receive a
job id, poll /v1/jobs/{id}, then read the finished profile.

Single-process and in-memory by design: the service runs as one uvicorn worker
against a local model, and jobs are cheap to re-run. Jobs do not survive a
restart, which the spec models explicitly as the ``expired_on_restart`` state.
"""

from __future__ import annotations

import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, Optional

from thumbnail_signal.service import channel as channel_analysis

# Channel scans are network-bound; a small pool bounds YouTube API concurrency.
_executor = ThreadPoolExecutor(max_workers=2)
_jobs: Dict[str, Dict[str, Any]] = {}
_lock = threading.Lock()

JOB_TTL_SECONDS = 1800
TOTAL_STEPS = 100


def submit(channel: str, *, force_refresh: bool = False) -> str:
    """Queue a scan and return its job id."""
    job_id = str(uuid.uuid4())
    now = time.time()

    with _lock:
        _prune(now)
        queued_ahead = sum(
            1 for job in _jobs.values() if job["state"] in ("queued", "running")
        )
        _jobs[job_id] = {
            "job_id": job_id,
            "channel": channel,
            "state": "queued",
            "step": "queued",
            "completed": 0,
            "total": TOTAL_STEPS,
            "queue_position": queued_ahead,
            "result_url": None,
            "error": None,
            "created_at": now,
        }

    _executor.submit(_run, job_id, channel, force_refresh)
    return job_id


def get(job_id: str) -> Optional[Dict[str, Any]]:
    with _lock:
        job = _jobs.get(job_id)
        return dict(job) if job else None


def _run(job_id: str, channel: str, force_refresh: bool) -> None:
    _update(job_id, state="running", step="resolving_channel", completed=10, queue_position=0)
    try:
        _update(job_id, step="scanning_uploads", completed=35)
        analysis = channel_analysis.analyse_channel(channel, force_refresh=force_refresh)

        _update(job_id, step="measuring_thumbnails", completed=80)
        # analyse_channel caches under the requested identifier, but the result
        # URL must use the canonical id so the follow-up GET resolves.
        channel_id = analysis["channel"]["channel_id"]

        _update(
            job_id,
            state="succeeded",
            step="complete",
            completed=TOTAL_STEPS,
            result_url=f"/v1/profiles/{channel_id}",
        )
    except channel_analysis.ChannelNotFound as exc:
        _fail_job(job_id, "channel_not_found", str(exc), retryable=False)
    except channel_analysis.ChannelUnavailable as exc:
        _fail_job(job_id, "channel_ineligible", str(exc), retryable=False)
    except Exception as exc:
        _fail_job(job_id, "scan_failed", f"Channel scan failed: {exc}", retryable=True)


def _fail_job(job_id: str, code: str, message: str, *, retryable: bool) -> None:
    _update(
        job_id,
        state="failed",
        step="failed",
        error={"code": code, "message": message, "retryable": retryable},
    )


def _update(job_id: str, **fields: Any) -> None:
    with _lock:
        job = _jobs.get(job_id)
        if job:
            job.update(fields)


def _prune(now: float) -> None:
    """Drop finished jobs past their TTL. Caller holds the lock."""
    stale = [
        jid
        for jid, job in _jobs.items()
        if now - job["created_at"] > JOB_TTL_SECONDS
        and job["state"] in ("succeeded", "failed")
    ]
    for jid in stale:
        del _jobs[jid]
