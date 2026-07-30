# Thumbnail Signal Performance-Era README (Archived)

Thumbnail Signal is a measurement-first review tool for long-form YouTube
thumbnails. The implemented V5 review keeps three claims separate:

1. A provisional research-informed design rubric.
2. Measured channel and niche context.
3. Empirical performance prediction, available only after its release gates
   pass.

V5 adds a quick category-aware review that needs only an image, proposed title,
and confirmed category. Its independent cold-start experiment did not pass the
release gates, so no cold-start performance prediction or inference bundle is
published. The V4.1 contextual model remains the active predictive release and
still fails closed when a request lacks sufficient channel context or its
versioned bundle cannot be verified.

## Current status

- V3 evidence is frozen by checksum in
  `artifacts/releases/v3-evidence-manifest.json`.
- The valid v3 result is macro channel AUC `0.5486`; it remains
  `DIAGNOSTIC_ONLY`.
- The v4 specification and configuration are published under
  `thumbnail-signal-spec-v4.md` and `config/v4/`.
- The adaptive V4.1 empirical study is `RELEASED`. Both evaluation regimes and
  all negative controls passed without changing a gate or threshold.
- The verified inference artifact is
  `artifacts/v4/inference-bundle.json`; its schema, model version, project-local
  path, and SHA-256 digest are checked before every runtime load.
- The additive V5 framework, category references, V3 API, and review interface
  are implemented. The sealed experiment selected a global-median candidate,
  failed the independent cold-start gates, and correctly withheld performance
  output.
- V5 implementation evidence is sealed in
  `artifacts/v5/implementation-manifest.json`; the evaluation decision is
  documented in `docs/v5-implementation-report.md`.
- Failed gates cannot be bypassed by an environment flag.

Public views are an associational proxy, not click-through rate or a causal
measurement of thumbnail effectiveness.

### How V4.1 works

V4.1 predicts one value:

```text
y = log((views + 1) / (expected baseline views + 1))
```

The expected baseline uses only earlier eligible uploads from the same channel.
The selected model is a fixed 50/50 blend:

- a strongly regularized Ridge model over upload age and channel-history
  baseline features, which preserves useful within-channel ordering;
- a low-capacity LightGBM Huber model over the same history, earlier
  relative-performance outcomes, duration, and each thumbnail's deviation from
  the channel's previous 20 thumbnail measurements.

The second component uses robust loss because the target is heavy-tailed.
Absolute image embeddings were not retained: they generalized worse across
unseen channels than strictly earlier channel-relative measurements.

### Released accuracy

| Evaluation regime | Baseline MAE | V4.1 MAE | MAE improvement | Pairwise accuracy | Calibration ECE |
|---|---:|---:|---:|---:|---:|
| Entire channels held out | 0.8576 | 0.8050 | 6.13% | 59.88% | 0.009 |
| Rolling chronological | 0.8270 | 0.7848 | 5.10% | 59.63% | 0.017 |

These are out-of-fold results over 28,306 eligible videos from 390 channels,
with 2,000 paired bootstrap resamples. Pairwise accuracy means that, for two
videos from the same channel, V4.1 orders the stronger observed outcome first
about 60% of the time. It is useful but not close to certainty, and it must not
be read as CTR accuracy or causal thumbnail lift.

## Repository map

- `src/thumbnail_signal/v4/`: rubric, OCR/CLIP measurement, normalized overlay
  geometry, causal-history labels, regression evaluation, and release state.
- `src/thumbnail_signal/v5/`: verified category references and the leakage-safe
  cold-start experiment.
- `src/thumbnail_signal/service/`: FastAPI service. V1 remains during migration;
  v2 exposes contextual profiles, analyses, and rankings; v3 adds quick and
  personalized category-aware analyses.
- `web/`: Next.js “Review Desk” interface.
- `config/v4/`: versioned rubric, prompt, target, ablation, and gate contracts.
- `artifacts/v4/`: v4 release and generated measurement/evaluation evidence.
- `config/v5/` and `artifacts/v5/`: category framework, cold-start contract,
  evaluation decision, and implementation manifest.
- `tests/`: deterministic rubric, leakage, gate, contract, and artifact tests.
- `web/tests/e2e/`: Playwright coverage for diagnostic, predictive, mobile,
  keyboard, overlay, accessibility, and candidate-count states.
- `graphify-out/`: interactive architecture graph and report.

`PRODUCT.md` and `DESIGN.md` are the product and visual registers.

## Run locally

The committed release and measurement-reference artifacts are sufficient to
start the application. You do not need to retrain a model or rerun the v4
experiment.

### Quick start

If dependencies and `.env.local` are already configured, start the two
processes from the repository root:

Terminal 1, FastAPI:

```bash
uv run uvicorn thumbnail_signal.service.main:app \
  --reload \
  --host 127.0.0.1 \
  --port 8000
```

Terminal 2, Next.js:

```bash
pnpm --dir web dev
```

Then open:

| URL | Purpose |
|---|---|
| `http://localhost:3000` | Review Desk home |
| `http://localhost:3000/score` | Review one thumbnail |
| `http://localhost:3000/compare` | Compare two or three candidates |
| `http://localhost:3000/how-we-score` | Plain-language scoring explanation |
| `http://localhost:3000/method` | V4.1 methodology and accuracy |
| `http://127.0.0.1:8000/live` | API liveness |
| `http://127.0.0.1:8000/ready` | Model and release readiness |

Use `Ctrl+C` in each terminal to stop the app. For a first-time setup, follow
the installation and configuration steps below.

### Prerequisites

- Python 3.12 or newer
- [`uv`](https://docs.astral.sh/uv/)
- Node.js with Corepack, or `pnpm` 11.8.0
- Optional: Tesseract for live OCR recognition

### 1. Install dependencies

From the repository root:

```bash
uv sync
corepack enable
pnpm install --frozen-lockfile
```

`pnpm` is pinned by the root `package.json`. If Corepack is already enabled,
the `corepack enable` command can be skipped.

### 2. Configure the YouTube API key

Create `.env.local` in the repository root:

```dotenv
YOUTUBE_API_KEY=your_youtube_data_api_key
```

The key is required for channel scans and channel-relative context. The
application and health endpoints still start without it, but channel requests
will report that context is unavailable. Do not commit `.env.local`.

For local development, no proxy configuration is required: the web app defaults
to `http://localhost:8000`, and both processes use `dev_secret` as their shared
request-signing secret. Never use that default outside local development.

### 3. Start the backend

In one terminal, from the repository root:

```bash
uv run uvicorn thumbnail_signal.service.main:app \
  --reload \
  --host 127.0.0.1 \
  --port 8000
```

The API is now available at `http://127.0.0.1:8000`.

### 4. Start the web app

In a second terminal, from the repository root:

```bash
pnpm --dir web dev
```

Open `http://localhost:3000`.

The Next.js app sends signed requests through `/api/proxy` to the FastAPI
service. The review flow uses the V3 category-aware analysis contract; channel
profiles and candidate ranking retain the V2/V4 contracts. Empirical lift,
probability, and performance ranking render only when the released V4.1 bundle
verifies and live channel context meets its coverage contract.

### 5. Check the running services

```bash
curl http://127.0.0.1:8000/live
curl http://127.0.0.1:8000/ready
```

`/live` should return `{"status":"ok"}`. With the committed V4.1 bundle,
`/ready` reports `V4_PREDICTIVE` and the availability of each V4 output. The
service still starts in diagnostic mode if the bundle cannot be verified.

### Optional local configuration

| Variable | Used by | Default | Purpose |
|---|---|---|---|
| `YOUTUBE_API_KEY` | Backend | None | Required for public channel scans and channel context |
| `SPACE_URL` | Web app | `http://localhost:8000` | FastAPI origin used by the signed proxy |
| `SPACE_SHARED_SECRET` | Both | `dev_secret` | Shared HMAC signing secret; values must match |
| `THUMBNAIL_SIGNAL_ALLOW_MODEL_DOWNLOAD` | Backend | Disabled | Set to `1` to allow the pinned CLIP model to download on first use |

By default, live semantic measurements use only a pinned CLIP model already in
the local Hugging Face cache. If it is absent, the app withholds those semantic
dimensions instead of substituting a score. Tesseract behaves similarly for OCR:
the rest of the rubric remains available, while OCR-backed evidence is marked
unavailable.

## Deploy

Production runs as two services:

```text
Browser -> Next.js /api/proxy -> FastAPI -> YouTube Data API and V4 artifacts
```

Deploy the FastAPI service first, then configure the Next.js service with its
public URL. Both services must receive the same private
`SPACE_SHARED_SECRET`; production must never use the local `dev_secret`
default.

See [`DEPLOY.md`](../../DEPLOY.md) for the complete deployment checklist, a concrete
Render plus Vercel walkthrough, required runtime artifacts, health checks,
rollback steps, and troubleshooting.

## API v2

- `GET /v2/profiles/{channel}` returns up to 40 recent long-form uploads with
  observed causal-history performance, rubric results, and nullable
  predictions.
- `POST /v2/analyses` measures one image under one title and channel.
- `POST /v2/rankings` measures two or three images under one shared title and
  channel.

Responses namespace `rubric`, `channel_context`,
`performance_prediction`, and `evidence`. Uploaded user images are measured in
memory and are not retained.

The V4 runtime is wired into these endpoints. It loads a released, data-only
Ridge plus LightGBM bundle only when `artifacts/v4/release.json` records both
passing evaluation regimes and a published bundle descriptor. The service then
verifies the bundle path, schema, model version, and SHA-256 checksum before
returning lift, probabilities, or candidate ordering. A missing, corrupt,
incomplete, under-covered, or failed-gate bundle fails closed to
`performance_prediction.available=false`.

## API v3

- `POST /v3/analyses` measures one image under a proposed title and confirmed
  category. `channel` is optional.
- Responses keep `framework`, `category_context`, `performance_prediction`,
  recommendations, overlays, and `evidence` in separate namespaces.
- Without a channel, the route returns a framework and category review while
  V5 cold-start performance remains explicitly unavailable.
- With a channel, the preserved V4.1 contextual prediction may appear only
  after its own verified release and history-coverage checks pass.

Uploaded images are measured in memory and are not retained.

## Build the frozen v4 measurement references

CLIP uses the immutable model revision declared in
`config/v4/hook-prompts.yaml`:

```bash
uv run python scripts/build_v4_semantic_reference.py --allow-download
```

OCR requires a local Tesseract executable. If it is absent, the builder exits
without substituting detector boxes or title text:

```bash
uv run python scripts/build_v4_ocr_reference.py
```

After both raw reference builders succeed, seal the channel-independent niche
quartiles:

```bash
uv run python scripts/build_v4_niche_reference.py
```

Then run the identical-fold, two-regime ablation study:

```bash
uv run python scripts/run_v4_experiment.py
```

The runner applies the one-standard-error rule, paired bootstraps, calibration,
pairwise gates, image-shuffle control, and title-image mismatch control. It
writes evaluation evidence atomically. Even a passing study does not publish
predictions until a versioned inference bundle exists.

After both regimes pass, fit and publish the data-only runtime bundle:

```bash
uv run python scripts/package_v4_inference_bundle.py
```

The packager refuses to publish a failed or unsupported selected model. Use
`--force` only when intentionally replacing an already published bundle with
the same sealed configuration.

## Verify

```bash
bash scripts/check_v4_quality.sh
pnpm lint
pnpm --dir web exec tsc --noEmit
pnpm build
pnpm --dir web exec playwright install chromium
pnpm --dir web test:e2e
```

The Playwright install command is needed only once per development machine.
