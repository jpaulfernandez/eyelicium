# Eyelicium

Eyelicium is an academic, ML-assisted review tool for YouTube thumbnails. It
helps creators inspect what catches the eye, what survives at feed size, and
how a draft compares with category conventions or a channel's recent visual
style.

The name combines the eye with the anglerfish's *illicium*, the lure that draws
attention before the rest of the fish is visible.

This is a school research project by
[Jan Paul Fernandez](https://janpaulfernandez.com) at AIM.

## What Eyelicium answers

A creator can upload a thumbnail, use a built-in sample, or compare two drafts.
The report keeps four questions separate:

1. **First look:** Does the human-choice model detect visual patterns associated
   with being noticed first on mobile or desktop?
2. **Design reading:** How does the image sit against the fixed seven-criterion
   research rubric?
3. **Category context:** Does it follow or depart from the selected category's
   visual conventions?
4. **Channel context:** Does it look familiar beside the creator's recent public
   uploads?

The report includes feed-sized previews, saliency and focal-region annotations,
plain-language definitions, category context, and suggested variations to test.

Eyelicium does **not** predict CTR, views, virality, or video performance. A
framework score is not a click probability, and a model preference is not a
promise that one thumbnail will outperform another.

## How it works

```text
thumbnail + title + category
             |
             +--> mobile and desktop first-look model
             +--> fixed visual-design measurements
             +--> category convention comparison
             +--> optional recent-channel comparison
             |
             v
      annotated creator report
```

The active application combines:

- a first-look model trained from 330 usable human choices;
- computer-vision measurements for saliency, hierarchy, subject separation,
  clutter, text, faces, and small-screen legibility;
- a fixed, versioned seven-criterion rubric;
- category reference distributions that do not change the rubric weights;
- an optional supervised category reading presented separately from the fixed
  review;
- public YouTube channel metadata only when a creator requests channel context.

Human survey choices do not retrain the design rubric. Uploaded drafts are
processed in memory and are not retained.

## Application structure

Eyelicium runs as two cooperating services:

```text
Browser
  |
  v
Next.js app in web/
  |
  | signed same-origin requests
  v
FastAPI app in src/thumbnail_signal/
  |
  +-- packaged model and research artifacts
  +-- OpenCV visual detectors
  +-- optional YouTube Data API
```

The participant-facing first-look experiment is a separate Next.js application
under `attention-study/`.

## Run locally

### Requirements

- Python 3.12 or newer
- [`uv`](https://docs.astral.sh/uv/)
- Node.js with Corepack
- pnpm 11.8.0, pinned by the root `package.json`
- Optional: Tesseract for live OCR evidence
- Optional: a YouTube Data API v3 key for channel comparison

### 1. Install dependencies

From the repository root:

```bash
uv sync
corepack enable
pnpm install --frozen-lockfile
```

### 2. Prepare the semantic model

The design, title, and category checks use a pinned image-and-text model. Cache
and verify it once per machine:

```bash
uv run python scripts/prepare_v5_runtime.py --allow-download
```

The command fails if the pinned model cannot be prepared. Eyelicium never
substitutes an invented semantic score.

### 3. Configure optional channel access

Create `.env.local` in the repository root:

```dotenv
YOUTUBE_API_KEY=your_youtube_data_api_key
```

The core thumbnail review works without this key. Channel comparison does not.
Do not commit `.env.local`.

The web app defaults to `http://localhost:8000` and both services default to the
local-only signing secret `dev_secret`. To use different values, create
`web/.env.local`:

```dotenv
SPACE_URL=http://localhost:8000
SPACE_SHARED_SECRET=replace_with_the_same_backend_secret
NEXT_PUBLIC_SITE_URL=http://localhost:3000
```

Export the same `SPACE_SHARED_SECRET` before starting FastAPI. Never use
`dev_secret` in production.

### 4. Start FastAPI

```bash
uv run uvicorn thumbnail_signal.service.main:app \
  --reload \
  --host 127.0.0.1 \
  --port 8000
```

Useful checks:

```bash
curl http://127.0.0.1:8000/live
curl http://127.0.0.1:8000/ready
curl http://127.0.0.1:8000/v5/version
```

### 5. Start Next.js

In a second terminal:

```bash
pnpm --dir web dev
```

Open [http://localhost:3000](http://localhost:3000).

### 6. Run the participant study

The standalone first-look study runs on port 3001:

```bash
pnpm --dir attention-study dev
```

Its storage, stimulus-building, and export workflow are documented in
[`docs/attention-study.md`](docs/attention-study.md).

## Main web routes

| Route | Purpose |
|---|---|
| `/` | Review one thumbnail or start with a sample |
| `/ab-test` | Compare two drafts under one title and category |
| `/report` | View the generated creator report |
| `/findings` | Read the brief visual data story |
| `/methodology` | Follow the research journey and model development |
| `/faq` | Read plain-language project answers |
| `/privacy` | See what is processed, retained, and discarded |

Legacy story and method routes redirect to the current findings and methodology
pages.

## API

Public status endpoints:

```text
GET /live
GET /ready
GET /v5/version
GET /v1/attention/version
```

Current analysis endpoints:

```text
POST /v5/analyses
POST /v5/channel-context
POST /v1/attention/score
POST /v1/attention/compare
```

Analysis routes require HMAC headers created by the Next.js `/api/proxy` route.
Browser clients should not call protected FastAPI endpoints directly.

`POST /v5/analyses` accepts multipart `image`, `title`, and `category`.
`POST /v5/channel-context` adds a public channel handle, URL, or ID but remains
separate so channel history cannot change the fixed review.

## Repository map

| Path | Purpose |
|---|---|
| `src/thumbnail_signal/service/` | FastAPI routes, request signing, channel context, and response assembly |
| `src/thumbnail_signal/features/` | Image, saliency, face, text, and structural measurements |
| `src/thumbnail_signal/attention/` | Human first-look scoring and comparison |
| `src/thumbnail_signal/v5/` | Category references and supervised research runtime |
| `config/v5/` | Current framework, rubric, and model contracts |
| `artifacts/attention/` | Packaged first-look model |
| `artifacts/detectors/` | Versioned OpenCV detector weights |
| `artifacts/v5/` | Current category and supervised-model artifacts |
| `web/` | Main Eyelicium Next.js application |
| `attention-study/` | Standalone first-look experiment |
| `tests/` | Backend, integrity, concurrency, and API contract tests |
| `web/tests/e2e/` | Browser, responsive-layout, accessibility, and product-flow tests |
| `docs/` | Active research and study documentation |
| `docs/archive/` | Historical specifications, reports, plans, and presentation material |

## Research boundaries

- The rubric weights are fixed in `config/v5/rubric.yaml`.
- Category selection changes the comparison reference, not the weights.
- First-look scores are relative model signals, not click probabilities.
- The public YouTube API does not expose CTR, so public views are not presented
  as thumbnail effectiveness.
- Historical performance-prediction experiments remain available for academic
  reproducibility but do not define the creator-facing product.
- Recommendations are variations to test, not instructions guaranteed to
  improve performance.
- Uploaded images are measured for the request and discarded.

The detailed current contract is in [`v5.md`](v5.md). Simple answers are in
[`FAQ.md`](FAQ.md).

## Train and package the first-look model

Maintainers with the private study export and source map can rebuild the
packaged attention artifact:

```bash
uv run python scripts/train_attention_model.py
uv run python scripts/package_v5_evidence.py
```

Raw study exports and private source maps stay under ignored
`artifacts/study/` paths. The running API reads only the packaged artifact in
`artifacts/attention/`.

## Verify

From the repository root:

```bash
uv run pytest -q
pnpm --filter thumbnail-signal-web exec tsc --noEmit
pnpm --dir web build
pnpm --dir web test:e2e
```

## Deploy

See [`DEPLOY.md`](DEPLOY.md) for the two-service production setup, required
artifacts, environment variables, health checks, smoke tests, rollback, and
troubleshooting.

## Documentation

Current project documents:

- [`PRODUCT.md`](PRODUCT.md): product register
- [`DESIGN.md`](DESIGN.md): visual and interaction register
- [`FAQ.md`](FAQ.md): plain-language FAQ
- [`v5.md`](v5.md): current research and scoring contract
- [`docs/attention-study.md`](docs/attention-study.md): first-look study protocol
- [`docs/v5-implementation-report.md`](docs/v5-implementation-report.md):
  implementation and integrity record
- [`docs/v5-multitask-experiment.md`](docs/v5-multitask-experiment.md):
  supervised classification and regression experiment
- [`docs/model-training-and-comparison.md`](docs/model-training-and-comparison.md):
  end-to-end training, runtime use, A/B comparison, and framework map
- [`docs/how-we-built-it.md`](docs/how-we-built-it.md): research and data story

Earlier product specifications, model reports, runbooks, and presentation
material are indexed in
[`docs/archive/README.md`](docs/archive/README.md).

Two historical specifications remain at the repository root because their
release manifests verify the original paths and checksums:

- [`thumbnail-signal-spec-v3.2.md`](thumbnail-signal-spec-v3.2.md)
- [`thumbnail-signal-spec-v4.md`](thumbnail-signal-spec-v4.md)

## Author

- Jan Paul Fernandez
- AIM
- [jpaul.fernandez18@gmail.com](mailto:jpaul.fernandez18@gmail.com)
- [janpaulfernandez.com](https://janpaulfernandez.com)
- Instagram: [@goofffball](https://www.instagram.com/goofffball/)
