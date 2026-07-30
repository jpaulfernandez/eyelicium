"""End-to-end smoke test against a running service, with real HMAC signing.

    uv run python scripts/smoke_api.py [channel]

Exercises the job queue, the channel profile, candidate scoring, comparison,
and the validation/replay rejections.
"""

import hashlib
import hmac
import json
import os
import sys
import time
import uuid

import httpx

BASE = os.environ.get("TS_API_BASE", "http://127.0.0.1:8000")
SECRET = os.environ.get("SPACE_SHARED_SECRET", "dev_secret")


def sign(method: str, path: str, body: bytes = b"", nonce: str | None = None) -> dict:
    timestamp = str(time.time())
    nonce = nonce or str(uuid.uuid4())
    content_sha256 = hashlib.sha256(body).hexdigest()
    client_hash = "smoke-test-client"
    canonical = f"{method}\n{path}\n{timestamp}\n{nonce}\n{content_sha256}\n{client_hash}"
    signature = hmac.new(SECRET.encode(), canonical.encode(), hashlib.sha256).hexdigest()
    return {
        "X-TS-Timestamp": timestamp,
        "X-TS-Nonce": nonce,
        "X-TS-Content-SHA256": content_sha256,
        "X-TS-Client-Hash": client_hash,
        "X-TS-Signature": signature,
    }


def thumbnail_bytes(video_id: str) -> bytes:
    return httpx.get(
        f"https://i.ytimg.com/vi/{video_id}/maxresdefault.jpg", timeout=20
    ).content


def main() -> int:
    channel = sys.argv[1] if len(sys.argv) > 1 else "@mkbhd"
    client = httpx.Client(timeout=180.0)
    failures = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(f"  {'PASS' if ok else 'FAIL'}  {name}{(' — ' + detail) if detail else ''}")
        if not ok:
            failures.append(name)

    print("\n[1] Release state")
    version = client.get(f"{BASE}/v1/version").json()
    print(f"  release_status={version['release_status']} model={version['model_version']}")
    check("version reports a real model", version["model_version"] != "3.2.0")

    # Expectations differ by branch: with TS_FORCE_PREDICTIVE the scoring
    # endpoints must answer, without it they must abstain. Asserting one shape
    # unconditionally would fail whenever the override is on.
    predictive = bool(version.get("candidate_scoring_enabled"))
    override = bool(version.get("gate_override"))
    print(f"  branch={'predictive' if predictive else 'diagnostic'} override={override}")
    if override:
        check("override is labelled, not disguised", "OVERRIDDEN" in version["release_status"])
        check("override carries a notice", bool(version.get("override_notice")))
        check("gates still reported as failed", version.get("gates_actually_passed") is False)

    print(f"\n[2] Channel scan job for {channel}")
    body = json.dumps({"channel": channel, "force_refresh": False}).encode()
    response = client.post(
        f"{BASE}/v1/profiles",
        content=body,
        headers={"Content-Type": "application/json", **sign("POST", "/v1/profiles", body)},
    )
    check("POST /v1/profiles accepted", response.status_code == 202, str(response.status_code))
    job_id = response.json()["job_id"]

    result_url, state = None, None
    for _ in range(60):
        job = client.get(
            f"{BASE}/v1/jobs/{job_id}", headers=sign("GET", f"/v1/jobs/{job_id}")
        ).json()
        state, result_url = job["state"], job.get("result_url")
        if state in ("succeeded", "failed"):
            break
        time.sleep(2)
    print(f"  job {state}, result_url={result_url}")
    check("channel scan succeeded", state == "succeeded", json.dumps(job.get("error")))
    if state != "succeeded":
        return 1

    print("\n[3] Channel profile")
    profile = client.get(f"{BASE}{result_url}", headers=sign("GET", result_url)).json()
    print(
        f"  {profile['channel_title']}: {profile['eligible_videos']} eligible / "
        f"{profile['scanned_videos']} scanned, {len(profile['baseline_thumbnails'])} measured"
    )
    print(f"  score_basis={profile['score_basis']} dispersion={profile['dispersion']}")
    check("profile returns real thumbnails", len(profile["baseline_thumbnails"]) >= 20)
    check("scores are observed, not predicted", profile["score_basis"].startswith("observed"))
    separating = [row for row in profile["lift_table"] if row["separates"]]
    print(f"  lift table: {len(separating)}/{len(profile['lift_table'])} features separate")
    for row in profile["lift_table"][:3]:
        print(
            f"    {row['feature']:24} top {row['top_median']:+.3f} vs bottom "
            f"{row['bottom_median']:+.3f} (diff {row['difference']:+.3f}, "
            f"CI {row['ci95']}) separates={row['separates']}"
        )

    top = profile["baseline_thumbnails"][0]
    image = thumbnail_bytes(top["id"])
    print(f"\n[4] Candidate scoring ({len(image) // 1024}KB image)")
    files = {"image": ("candidate.jpg", image, "image/jpeg")}
    data = {
        "title": top["title"][:100],
        "channel_id": profile["channel_id"],
        "profile_version": profile["profile_version"],
    }
    score = client.post(
        f"{BASE}/v1/scores", files=files, data=data, headers=sign("POST", "/v1/scores")
    )
    check("POST /v1/scores succeeds", score.status_code == 200, score.text[:200])
    payload = score.json()
    print(f"  mode={payload['mode']} abstain={payload['abstain']} confidence={payload['confidence']}")
    print(f"  reason: {payload['abstain_reason']}")
    print(f"  detected: {json.dumps(payload['detected'])}")
    for observation in payload["observations"]:
        print(f"    - {observation}")
    if predictive:
        check("predictive mode places the candidate", not payload["abstain"] and payload["position"] is not None)
        check("factors explain the score", bool(payload["strengths"] or payload["weaknesses"]))
        for factor in payload["strengths"][:2]:
            print(f"    + {factor['detail']}")
        for factor in payload["weaknesses"][:2]:
            print(f"    - {factor['detail']}")
    else:
        check("diagnostic mode abstains from placing", payload["abstain"] and payload["position"] is None)
    check("image was actually measured", payload["detected"]["text_coverage_pct"] is not None)

    print("\n[5] Two different images must measure differently")
    other = thumbnail_bytes(profile["baseline_thumbnails"][-1]["id"])
    score2 = client.post(
        f"{BASE}/v1/scores",
        files={"image": ("other.jpg", other, "image/jpeg")},
        data=data,
        headers=sign("POST", "/v1/scores"),
    ).json()
    differs = score2["detected"] != payload["detected"]
    check("different image yields different measurements", differs)
    print(f"  other detected: {json.dumps(score2['detected'])}")

    print("\n[6] Same image, different title — image features must not move")
    same_image = client.post(
        f"{BASE}/v1/scores",
        files={"image": ("candidate.jpg", image, "image/jpeg")},
        data={**data, "title": "A Completely Different Title 12345"},
        headers=sign("POST", "/v1/scores"),
    ).json()
    visual_stable = (
        same_image["detected"]["text_coverage_pct"] == payload["detected"]["text_coverage_pct"]
        and same_image["detected"]["contrast"] == payload["detected"]["contrast"]
    )
    check("visual measurements depend on the image, not the title", visual_stable)

    print("\n[7] Comparison")
    compare = client.post(
        f"{BASE}/v1/comparisons",
        files={
            "image_a": ("a.jpg", image, "image/jpeg"),
            "image_b": ("b.jpg", other, "image/jpeg"),
        },
        data={
            "title_a": top["title"][:100],
            "title_b": profile["baseline_thumbnails"][-1]["title"][:100],
            "channel_id": profile["channel_id"],
            "profile_version": profile["profile_version"],
        },
        headers=sign("POST", "/v1/comparisons"),
    )
    check("POST /v1/comparisons succeeds", compare.status_code == 200, compare.text[:200])
    verdict = compare.json()
    print(f"  verdict={verdict['verdict']} probability={verdict['pairwise_preference_probability']}")
    check("G9 failure forces too_close", verdict["verdict"] == "too_close")
    for row in verdict["differences"][:3]:
        print(f"    {row['label']:28} a={row['a']:.3f} b={row['b']:.3f} Δ{row['difference']:+.3f}")

    print("\n[8] Validation and replay")
    bad_type = client.post(
        f"{BASE}/v1/scores",
        files={"image": ("x.txt", b"not an image", "text/plain")},
        data=data,
        headers=sign("POST", "/v1/scores"),
    )
    check(
        "non-image rejected with typed code",
        bad_type.status_code == 415
        and bad_type.json()["error"]["code"] == "unsupported_media_type",
        bad_type.text[:120],
    )

    corrupt = client.post(
        f"{BASE}/v1/scores",
        files={"image": ("x.jpg", b"\xff\xd8notreallyajpeg", "image/jpeg")},
        data=data,
        headers=sign("POST", "/v1/scores"),
    )
    check(
        "corrupt image rejected",
        corrupt.status_code == 400 and corrupt.json()["error"]["code"] == "undecodable_image",
        corrupt.text[:120],
    )

    nonce = str(uuid.uuid4())
    path = "/v1/jobs/replay-probe"
    first = client.get(f"{BASE}{path}", headers=sign("GET", path, nonce=nonce))
    second = client.get(f"{BASE}{path}", headers=sign("GET", path, nonce=nonce))
    check(
        "replayed nonce rejected",
        second.status_code == 401 and second.json()["error"]["code"] == "nonce_replayed",
        f"first={first.status_code} second={second.status_code}",
    )

    unsigned = client.get(f"{BASE}/v1/profiles/{profile['channel_id']}")
    check("unsigned request rejected", unsigned.status_code == 401)

    print(f"\n{'ALL CHECKS PASSED' if not failures else 'FAILURES: ' + ', '.join(failures)}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
