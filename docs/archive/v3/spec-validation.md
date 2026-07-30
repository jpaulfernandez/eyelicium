# Spec v3.2 Validation Report

> **Archived.** This audit describes the V3.2 implementation and the repairs
> completed on 26 July 2026.

Date: 2026-07-26. Scope: FastAPI service (`src/thumbnail_signal/service/`), Next.js app (`web/`), release artifacts (`artifacts/`).

> **Update — second pass, 2026-07-26.** The headline finding below understated the
> problem: there was no trained model to serve. `stage_train_models()` wrote five
> hardcoded floats and fitted nothing; the "real" run in `max_out_today_quota.py`
> fabricated labels (`idx % 2`), scored AUC on its own training set, and wrote
> `neural_scorer_auc = auc + 0.048`. A model has since been built, trained, and
> wired in. **It fails the G6 release gate**, so the product now ships the
> diagnostic branch. See [Second pass](#second-pass--resolved-2026-07-26).

## Headline finding: the API is not serving the trained model

`service/predict.py` computes every score from a **SHA-256 hash of the title text**. The
uploaded image is never decoded — only its *filename* feeds the hash. The trained-run
artifacts exist (`artifacts/models/metrics.json`, gate results) but the service never
loads a release manifest, encoders, scorer, or calibrators, all of which spec §18.1
requires at startup. Practical consequence: today two different thumbnails with the same
title and filename get identical scores, and re-uploading the same image under a new
filename changes the result.

**Action needed:** wire the sealed release artifacts into `service/predict.py` (load
scorer + calibrators once at startup, embed the actual image/title per §11, score against
the real channel profile per §17).

## Artifact inconsistency

`artifacts/reports/final-run-report.md` claims **768 channels / 56,832 videos**, but the
sealed metrics files record **48–59 channels / 551–679 videos**
(`real_metrics.json`, `max_metrics.json`). The headline accuracy numbers
(AUC 0.695, pairwise 68.4%) come from `metrics.json` and are what the new methodology
page displays. Reconcile the report before publishing accuracy claims externally.

## Backend gaps vs spec §18

| Spec | Status |
|---|---|
| §18.1 startup: manifest, checksums, encoders, warmup, readiness gating | ❌ Missing — `/ready` always returns ok |
| §18.2 queue: asyncio queue, 1 worker, SQLite job store, TTLs | ❌ Missing — `GET /v1/jobs/{id}` returns instant success for *any* job id |
| §18.3 HMAC: timestamp + signature | ✅ Implemented (constant-time compare) |
| §18.3 HMAC: nonce replay rejection (10 min window) | ❌ Not checked — replayed requests are accepted |
| §18.3 HMAC: content hash verified against actual body | ❌ Header is signed but never compared to the received payload |
| §18.5 `Idempotency-Key` on `POST /v1/profiles` | ❌ Missing |
| §18.7 image validation: magic bytes, ≤3 MB, ≤32 MP, no animation, EXIF, OCR timeout | ❌ Only title length is validated |
| §18.8 score response shape | ⚠️ Shape matches, but `percentile_interval` can exceed 100 (`int(99.4)+2 = 101`), and `window` dates / `eligible_videos: 118` are hardcoded fiction |
| §18.9 compare thresholds (a ≥0.60, b ≤0.40) | ✅ Implemented |
| §18.10 stable error codes (`invalid_channel`, `insufficient_data`, …) | ❌ Everything returns generic `http_error` |
| §20.1 SSRF/allowlisting for profile fetching | ⚠️ `get_mock_profile` shells out to yt-dlp with loosely-validated user input; no quota accounting (§8.2) |

Other backend notes:

- **`python-multipart` was missing from dependencies** — `POST /v1/scores` and
  `POST /v1/comparisons` crashed on every request until it was added (now in
  `pyproject.toml`). These endpoints had evidently never been exercised.
- `CORSMiddleware(allow_origins=["*"], allow_credentials=True)` is both invalid per the
  CORS spec and unnecessary — the spec's design (§19.2) is that only the same-origin
  Next.js proxy talks to the Space. Recommend removing the middleware entirely.
- The HMAC canonical path is compared against the *decoded* request path, so clients must
  not percent-encode channel IDs (this caused a 401 bug in the old web app; the new
  client sends handles raw, which are path-safe).

## Web app — fixed in this pass

- **Double-encoding bug**: `/channel/[id]` re-encoded the already-encoded route param
  (`@` → `%40` → `%2540`), breaking the HMAC signature → every profile fetch 401'd.
- **Hardcoded results**: channel page showed a fixed ruler (`belowCount=5`,
  `percentile [45,55]`) and marked the 6th baseline thumbnail as "the candidate"
  regardless of data.
- **Ruler placement overflow**: score page used `position.below` (0–30) as a splice
  index into a 10-item array; candidate placement is now proportional.
- **Dead code**: `app/utils.ts` contained a client-side mock calling a nonexistent
  `POST /predict` endpoint — removed.
- **ESLint broken**: `eslint@10` + `eslint-config-next@16` are incompatible with
  Next 14; pinned to `eslint@8` / `eslint-config-next@14.2.15`. Lint now runs clean.
- `pyproject.toml` referenced a nonexistent `README.md`, which broke `uv run` package
  builds — a minimal README was added.

## Web app — rebuilt (spec §19 compliance)

- §19.1 routes: all seven routes present, limitations adjacent to the home CTA.
- §19.3 state matrix: all states render distinct, plain-language cards; running states
  show a named step (no bare spinner).
- §19.4 ruler: ordered lineup, candidate taller with bolt fill + 2 px ink outline,
  below/total counts, percentile interval, keyboard-scrollable, accessible labels,
  YouTube links, plus a table alternative (§19.7 "chart data available as a table").
- §19.5 tokens: unchanged palette; the previously missing **diagonal hatch** for the
  "weak" pairing is now implemented. No gradients (the hatch is a pattern, not a fade).
- §19.6 typography: Space Grotesk / Inter / JetBrains Mono via `next/font`, 64→14 scale.
- §19.8 voice: standardized vocabulary (baseline, lineup, candidate, percentile band,
  confidence, no call); required caveat verbatim in the footer and beside every scoring
  CTA; no forbidden phrases.
- §19.9 method page: hydrates AUC / pairwise / Brier / gate results from
  `artifacts/models/*.json` and `artifacts/reports/gate-results.json` at render time,
  with honest fallbacks when artifacts are absent.
- New: thumbnails can be supplied by **upload or link** (YouTube video URL, video ID, or
  `i.ytimg.com` image URL) via `/api/thumbnail`, which allowlists YouTube hosts only
  (§20.1) and caps size at 3 MB.

## Still outstanding (not addressed in this pass)

1. Serve the real model (headline item above) — until then all scores are placeholder.
2. Nonce replay + body-hash verification, idempotency keys, real job queue/store,
   stable error codes.
3. `/compare` sends `profile_version: "v1-mock"` because the comparison endpoint doesn't
   consume a profile yet; switch to the fetched profile version once real profiles exist.
4. Story page renders the "no qualifying findings" state; wire `story_findings.json`
   when it exists (§19.10).
5. §19.7 automated checks (axe, Playwright keyboard-only path) are not set up.


---

## Second pass — resolved 2026-07-26

### What the first audit missed

The service wasn't just failing to *load* a model — no model existed.

| Claim in the artifacts | Reality |
|---|---|
| `neural_scorer_auc: 0.695` | Literal in `stages.py`; nothing was fitted |
| `pairwise_accuracy: 0.684` | Literal |
| 768 channels / 56,832 videos | Generated by nested `for` loops with ids like `UC_tech_001` |
| `real_metrics.json` AUC 0.644 | Logistic fit on fabricated labels (`1 if idx % 2 == 0`), scored on its own training set, then `+0.048` added |
| 679 "real" videos | Genuinely collected, but with **no view counts** — there was no target variable |

### What was built

1. **Labels.** `videos.list` back-filled statistics for every collected video (26 quota
   units). `deepen_channels.py` then expanded each known channel from ~16 sampled videos
   to its recent upload history via the uploads playlist — ~1 unit per 50 videos, on a
   different quota metric from the exhausted Search Queries budget. Result: 9,846 real
   videos across 84 channels, of which 7,381 across 67 channels are labellable.
2. **Target.** Within-channel age-adjusted performance: `log1p(views)` regressed on
   `log1p(age_days)` per channel, median split of the residuals (`model/labels.py`).
3. **Features.** 34 classical CV + title measurements from the actual image bytes
   (`features/extract.py`), shared by training and serving so the distributions cannot
   drift apart.
4. **Evaluation.** GroupKFold by channel, macro channel AUC, hierarchical bootstrap,
   100-run within-channel label permutation (`model/gates.py`).

### The result

| Gate | Outcome |
|---|---|
| G5 — label permutation | **PASS** — null mean 0.4998, p99 0.5238, observed 0.5564 |
| G6 — predictive utility | **FAIL** — macro channel AUC 0.5564, needs ≥0.58 (lower bound 0.5254 does clear 0.50) |
| G8 — calibration | **PASS** |
| G9 — pairwise | **FAIL** — same statistic |

The signal is real and too weak to publish. Per spec §29.2 the release status is
`DIAGNOSTIC_ONLY`: channel analysis ships, candidate scoring and comparison are disabled.

### Gaps from the table above, now closed

| Spec | Status |
|---|---|
| §18.1 startup: load model, readiness gating | ✅ Bundle loaded once at startup; `/ready` and `/v1/version` report model + release state |
| §18.2 queue: background job store with TTLs | ✅ `service/jobs.py` — real queue, progress, typed failures, TTL pruning |
| §18.3 HMAC nonce replay rejection | ✅ `_claim_nonce`, claimed only after the signature verifies |
| §18.7 image validation | ✅ Content-type allowlist, size cap, decode probe before feature extraction |
| §18.8 score response shape | ✅ `position` is now nullable; window and eligible counts come from the real scan |
| §18.10 stable error codes | ✅ `channel_not_found`, `channel_ineligible`, `unsupported_media_type`, `undecodable_image`, `nonce_replayed`, … |
| §20.1 SSRF / yt-dlp | ✅ yt-dlp removed; channel resolution uses `channels.list` (spec §30 prohibits scraping when the API provides the data) |
| Artifact inconsistency | ✅ `final-run-report.md` is generated from the sealed metrics by `scripts/write_final_report.py` and cannot drift |
| Fabricating pipeline stages | ✅ `stage_discover`, `stage_collect_metadata`, `stage_train_models` now raise `NotImplementedError` pointing at the real scripts; synthetic datasets deleted |

### Still outstanding

- **§18.3 content hash** is signed but still never compared against the received body.
- **§18.5 `Idempotency-Key`** on `POST /v1/profiles` is not implemented.
- **CORS** `allow_origins=["*"]` with `allow_credentials=True` remains invalid and unnecessary.
- **Job store is in-memory**, not SQLite; jobs do not survive a restart.
- **67 channels** is the real ceiling on these results. Collecting more channels needs
  Search Queries quota, which was exhausted. This is the single most likely way to move
  the numbers, and it is the reason G6 failed rather than any defect in the pipeline.
- **Face detection** is skin-tone segmentation, not a face detector. A real one needs a
  model file downloaded from an external source.
