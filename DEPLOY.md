# Deploy Eyelicium

Eyelicium runs as two production services:

```text
Browser
  |
  v
Next.js app in web/
  |
  | same-origin /api requests signed with HMAC-SHA256
  v
FastAPI app in src/thumbnail_signal/
  |
  +-- YouTube Data API
  +-- OpenCV detectors
  +-- packaged research and model artifacts
```

The simplest hosted setup is:

- Next.js on Vercel
- FastAPI on Render, Railway, Fly.io, or another long-running Python host

The examples below use Vercel and Render, but the build and start commands are
provider-independent. The separate participant app under `attention-study/` is
not part of this guide.

## 1. Production checklist

Before deploying, confirm that:

- The API uses Python 3.12 or newer.
- The web build has Node.js, Corepack, and the pnpm version pinned in the root
  `package.json`.
- Both services deploy from the same tested commit.
- The complete versioned runtime artifacts are present.
- The API can make outbound HTTPS requests to YouTube.
- The build can reach Hugging Face once to cache the pinned semantic model.
- The same strong `SPACE_SHARED_SECRET` is configured on both services.
- `YOUTUBE_API_KEY` is configured if channel comparison should work.
- The API starts with one worker and one replica.

Use one API process because replay nonces and channel caches are currently kept
in process memory. Scaling to multiple workers or replicas requires a shared
nonce and cache store first.

Generate the shared secret once:

```bash
openssl rand -hex 32
```

Store it in each provider's encrypted environment-variable settings. Do not
commit it to `.env`, paste it into an issue, or expose it in a build log.

## 2. Keep the runtime files together

Deploy from the repository root. The Python service resolves configuration and
artifacts relative to that root, while the Next.js build reads selected
evidence files from the parent of `web/`.

At minimum, keep these paths and their relative layout:

```text
src/
config/v4/
config/v5/
artifacts/attention/first-look-general-v1.json
artifacts/data/training_set.json
artifacts/detectors/
artifacts/diagnostics/structural-cache.npz
artifacts/diagnostics/structural.json
artifacts/diagnostics/channel-segments.json
artifacts/models/metrics.json
artifacts/reports/dataset-shape.json
artifacts/reports/gate-results.json
artifacts/v4/inference-bundle.json
artifacts/v4/ocr-reference.npz
artifacts/v4/release.json
artifacts/v4/semantic-reference.npz
artifacts/v5/
```

Some V4-named files remain required because the current V5 measurement engine
shares its frozen reference distributions with the earlier research code. Do
not rename or move them.

Do not deploy local or private working data:

```text
.env
.env.local
.venv/
node_modules/
web/.next/
web/test-results/
artifacts/thumbnails/
artifacts/study/exports/
artifacts/study/*-source-map.json
```

The safest deployment contract is the exact tested checkout. If large artifacts
are stored with Git LFS or another artifact store, download them before the API
build runs and before the Next.js build reads them.

## 3. Validate before deployment

Run these commands from the repository root:

```bash
uv sync --frozen
uv run --frozen python scripts/prepare_v5_runtime.py --allow-download
uv run --frozen pytest -q

corepack enable
pnpm install --frozen-lockfile
pnpm --filter thumbnail-signal-web exec tsc --noEmit
pnpm --dir web build
pnpm --dir web test:e2e
```

`prepare_v5_runtime.py` downloads and verifies the exact pinned semantic model.
If it fails, stop the deployment instead of launching a partially prepared API.

## 4. Deploy the FastAPI service

Create a Python web service whose root directory is the repository root.

### Modal

The repository includes `modal_app.py`, which packages the FastAPI service,
the pinned semantic model, and only the runtime artifacts listed above. The
Modal function is limited to one container because replay nonces and channel
caches are process-local.

Create an encrypted Modal Secret named `eyelicium-api` with the same
`SPACE_SHARED_SECRET` used by Next.js and, when channel comparison is enabled,
the YouTube API key:

```bash
python3 -m modal secret create eyelicium-api \
  SPACE_SHARED_SECRET="$SPACE_SHARED_SECRET" \
  YOUTUBE_API_KEY="$YOUTUBE_API_KEY"
```

Deploy from the repository root:

```bash
python3 -m modal deploy modal_app.py
```

The command prints the persistent Web Function URL. Verify `/live`, `/ready`,
and `/v5/version` at that origin using the checks below. Set the Next.js
`SPACE_URL` to the Modal origin without a trailing slash.

### Build and start settings

| Setting | Value |
|---|---|
| Runtime | Python 3.12+ |
| Root directory | Repository root |
| Build command | `pip install uv && uv sync --frozen --no-dev && uv run --frozen --no-dev python scripts/prepare_v5_runtime.py --allow-download` |
| Start command | `uv run --frozen --no-dev uvicorn thumbnail_signal.service.main:app --host 0.0.0.0 --port "$PORT" --workers 1` |
| Health-check path | `/live` |
| Workers | `1` |
| Replicas | `1` |

The service must bind to `0.0.0.0` and the port supplied by the host. Do not use
`--reload` in production. Render documents this port-binding requirement in its
[web-service guide](https://render.com/docs/web-services).

### API environment variables

| Variable | Required | Purpose |
|---|---:|---|
| `SPACE_SHARED_SECRET` | Yes | Verifies requests signed by the Next.js proxy |
| `YOUTUBE_API_KEY` | For channel comparison | Reads public channel and upload data through YouTube Data API v3 |
| `HF_HOME` | Recommended | Keeps the Hugging Face cache in a known location available during build and runtime |
| `THUMBNAIL_SIGNAL_ALLOW_MODEL_DOWNLOAD` | Usually no | Set to `1` only if runtime downloads are intentionally allowed; the build command already prepares the model |
| `THUMBNAIL_SIGNAL_ROOT` | Usually no | Absolute repository root when the package is installed somewhere else |
| `ATTENTION_MODEL_PATH` | Usually no | Override for the packaged first-look model |
| `PORT` | Host supplied | Port used by Uvicorn |

If `HF_HOME` is set, use the same value during the build and at runtime. The
location must be writable and must survive into the deployed service image.

The YouTube key should be restricted to the YouTube Data API and, where the
provider supports it, to the API service's outbound identity. Never expose it
to the browser or add it to a `NEXT_PUBLIC_` variable.

### Verify the API

Replace the example with the deployed API origin:

```bash
export EYELICIUM_API_URL="https://eyelicium-api.example.com"

curl --fail-with-body "$EYELICIUM_API_URL/live"
curl --fail-with-body "$EYELICIUM_API_URL/ready"
curl --fail-with-body "$EYELICIUM_API_URL/v5/version"
```

Expected liveness response:

```json
{"status":"ok"}
```

In `/ready`, confirm:

- `status` is `ok`
- `framework_ready` is `true`
- `release_status` is `V5_FRAMEWORK_ACTIVE`
- the attention model is available

`/live` is intentionally the provider health check because it answers quickly.
Use `/ready` as the deeper post-deployment check. Render's HTTP health-check
behavior is documented in its
[health-check guide](https://render.com/docs/health-checks).

## 5. Deploy the Next.js app to Vercel

Import the same repository as a new Vercel project.

### Vercel project settings

| Setting | Value |
|---|---|
| Framework preset | Next.js |
| Root directory | `web` |
| Include source files outside the root directory | Enabled |
| Install command | `pnpm install --frozen-lockfile` |
| Build command | `pnpm build` |
| Output directory | Leave at the Next.js default |

The outside-root option is required because the findings and methodology pages
read versioned evidence under the repository-level `artifacts/` and `config/`
directories during the build. See Vercel's
[monorepo documentation](https://vercel.com/docs/monorepos/monorepo-faq).

### Web environment variables

| Variable | Required | Example |
|---|---:|---|
| `SPACE_URL` | Yes | `https://eyelicium-api.example.com` |
| `SPACE_SHARED_SECRET` | Yes | The exact secret configured on FastAPI |
| `NEXT_PUBLIC_SITE_URL` | Recommended | `https://eyelicium.example.com` |

Use origins without a trailing slash.

`SPACE_URL` and `SPACE_SHARED_SECRET` are server-only. Do not give either a
`NEXT_PUBLIC_` prefix. `NEXT_PUBLIC_SITE_URL` is intentionally public and sets
canonical links, Open Graph URLs, sitemap entries, and structured-data URLs.

Set the variables for Production. Set suitable Preview values as well if
preview deployments should call an API. Vercel applies changed environment
variables only to new deployments, so redeploy after changing them. See
[Vercel environment variables](https://vercel.com/docs/environment-variables).

The `/api/proxy` route waits for image analysis and channel comparison. Make
sure the hosting plan's server-function duration is long enough for the slowest
request. If that is not possible, host the Next.js app as a long-running Node
service instead.

Deploy the web project only after the API readiness checks pass.

## 6. End-to-end smoke test

Set both public origins:

```bash
export EYELICIUM_API_URL="https://eyelicium-api.example.com"
export EYELICIUM_WEB_URL="https://eyelicium.example.com"
```

Check the public surfaces:

```bash
curl --fail-with-body "$EYELICIUM_API_URL/live"
curl --fail-with-body "$EYELICIUM_API_URL/ready"
curl --fail-with-body --head "$EYELICIUM_WEB_URL/"
curl --fail-with-body --head "$EYELICIUM_WEB_URL/findings"
curl --fail-with-body --head "$EYELICIUM_WEB_URL/methodology"
curl --fail-with-body "$EYELICIUM_WEB_URL/robots.txt"
curl --fail-with-body "$EYELICIUM_WEB_URL/sitemap.xml"
```

Then verify these flows in the browser:

1. Open a built-in sample without uploading a file.
2. Upload one JPEG, PNG, or WebP thumbnail and create a report.
3. Run an A/B comparison with two samples.
4. Add a public YouTube channel and confirm the recent-upload filmstrip loads.
5. Confirm the tested thumbnail and recent thumbnails retain a 16:9 crop.
6. Inspect the page source and confirm canonical and structured-data URLs use
   the production domain.

A direct request to a protected FastAPI analysis endpoint should return `401`
without signed headers. Normal browser traffic must go through the Next.js
`/api/proxy` route.

## 7. Self-host both services

On a Linux server, install and build from the repository root:

```bash
pip install uv
uv sync --frozen --no-dev
uv run --frozen --no-dev python scripts/prepare_v5_runtime.py --allow-download

corepack enable
pnpm install --frozen-lockfile
pnpm --dir web build
```

Start FastAPI:

```bash
export YOUTUBE_API_KEY="..."
export SPACE_SHARED_SECRET="..."
export PORT=8000

uv run --frozen --no-dev uvicorn thumbnail_signal.service.main:app \
  --host 0.0.0.0 \
  --port "$PORT" \
  --workers 1
```

Start Next.js in a separate process:

```bash
export SPACE_URL="http://127.0.0.1:8000"
export SPACE_SHARED_SECRET="..."
export NEXT_PUBLIC_SITE_URL="https://eyelicium.example.com"

pnpm --dir web start --hostname 0.0.0.0 --port 3000
```

Put a TLS reverse proxy and process supervisor in front of the services. Expose
Next.js to users. Keep FastAPI private when the hosting topology allows it; if
it must be public, the protected endpoints still require the signed proxy
headers.

## 8. Deployment order and rollback

Use this order for a release:

1. Deploy FastAPI from the tested commit.
2. Check `/live`, `/ready`, and `/v5/version`.
3. Deploy Next.js from the same commit.
4. Run the end-to-end smoke test.
5. Promote the deployment or point the production domain to it.

For a rollback, restore code, configuration, and packaged artifacts from the
same known-good commit. Then repeat the API readiness checks and browser smoke
test. Do not roll back a model file independently from its checksum-bearing
configuration.

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| API never becomes healthy | Wrong bind address or port | Bind Uvicorn to `0.0.0.0` and `$PORT` |
| `/ready` reports `degraded` | Semantic model or a versioned artifact is unavailable | Check `HF_HOME`, the model preparation log, artifact paths, and checksums |
| Web proxy returns `500` | API is unreachable or the proxy configuration is wrong | Check `SPACE_URL`, service networking, and API logs |
| Protected API route returns `401` through the app | Shared secrets differ | Set the same `SPACE_SHARED_SECRET` on both services and redeploy |
| Channel comparison is unavailable | YouTube key is missing, restricted, or out of quota | Check `YOUTUBE_API_KEY`, API restrictions, and quota |
| Channel filmstrip images do not load | YouTube image fetches are blocked or the web route is failing | Check outbound HTTPS and requests to `/api/thumbnail` |
| A/B review ends before results appear | API process is stale, an artifact is missing, or the request timed out | Redeploy the latest API, inspect its exception log, and confirm one worker |
| Upload returns `413` | Payload is too large | Keep each image below 8 MB and the complete proxied request below 25 MB |
| Semantic checks are unavailable | Pinned model was not cached into the runtime image | Run `prepare_v5_runtime.py --allow-download` during the build |
| OCR checks are unavailable | Tesseract is not installed | Use a host image with Tesseract if full OCR evidence is required |
| Findings or methodology omit evidence | Next.js could not read files above `web/` | Enable outside-root source files and deploy the required artifacts |
| SEO URLs point to the wrong domain | Public site origin is missing or stale | Set `NEXT_PUBLIC_SITE_URL` and redeploy |
| Long request ends with a gateway timeout | Web function or proxy timeout is too short | Increase the duration or use a long-running Node host |

## Official deployment references

- [Vercel monorepos](https://vercel.com/docs/monorepos)
- [Vercel environment variables](https://vercel.com/docs/environment-variables)
- [Render web services](https://render.com/docs/web-services)
- [Render health checks](https://render.com/docs/health-checks)
- [Modal Web Functions](https://modal.com/docs/guide/webhooks)
- [Modal deployments](https://modal.com/docs/guide/managing-deployments)
- [Modal Secrets](https://modal.com/docs/guide/secrets)
- [uv locking and syncing](https://docs.astral.sh/uv/concepts/projects/sync/)
