# First Look attention study

First Look is a standalone participant application under `attention-study/`.
It is separate from the Thumbnail Signal analyzer and should be deployed as a
second Vercel project with its own domain, environment, and storage.

The education pilot contains 500 thumbnails in 25 fixed source grids. Five
balanced recruitment packs cover all grids, and each source grid occurs in
exactly two packs. Device determines the presentation protocol:

- `desktop20`: 20 thumbnails in a 5 by 4 grid;
- `mobile10`: one fixed 10-thumbnail half in a 2 by 5 portrait grid.

Both protocols run for 10 rounds. They must be analyzed separately because a
choice among 10 candidates is not equivalent to a choice among 20.

The study measures **first-choice salience within a fixed grid**. It is an
attention proxy, not eye tracking, proof of unconscious attention, or a test
of whether a thumbnail is objectively good. Titles, channel names, view
counts, and model labels are hidden.

## Why education is the reference population

Education is the largest labeled category in the current source dataset, with
9,565 eligible rows. Starting with one category reduces a major confound:
otherwise a classifier can learn that categories look different instead of
learning what wins attention among comparable thumbnails.

This is a reference pilot, not a universal thumbnail dataset. Any result from
this version should be described as applying to educational-video thumbnails.
To test generalization, rebuild the protocol as a new study version for
entertainment, gaming, food, technology, or another category, then evaluate
out-of-category performance. Do not silently combine categories into the same
target without modeling category and grid context.

For example, create a separate gaming replication with:

```bash
uv run python scripts/build_attention_study_set.py \
  --study-version first-look-gaming-v1 \
  --category gaming \
  --seed first-look-gaming-v1
```

## Recommended sample

### Desktop

Use 50 completed desktop participants: 10 completions for each of the five
packs. This gives every thumbnail exactly 20 human judgments:

```text
50 participants × 10 rounds = 500 grid judgments
500 grid judgments × 20 thumbnails = 10,000 exposure rows
```

Those rows contain 500 selected exposures and 9,500 non-selected exposures.
Each thumbnail has 20 opportunities to be selected.

Use a separate recruitment URL for each pack:

```text
https://YOUR_DOMAIN/?pack=p01
https://YOUR_DOMAIN/?pack=p02
https://YOUR_DOMAIN/?pack=p03
https://YOUR_DOMAIN/?pack=p04
https://YOUR_DOMAIN/?pack=p05
```

Assign links in rotation and aim for 10 completed sessions per URL. Starting
about 12 people per pack provides a modest allowance for abandonment; monitor
completed-session counts and keep recruitment balanced. If the URL has no
`pack` parameter, the app assigns one deterministically from the anonymous
session ID. That is useful for informal testing but does not guarantee exact
pack quotas.

### Mobile

Use 100 completed mobile participants: 10 for each pack and presentation
variant combination. These are the 10 recruitment cohorts:

```text
?pack=p01&variant=a   ?pack=p01&variant=b
?pack=p02&variant=a   ?pack=p02&variant=b
?pack=p03&variant=a   ?pack=p03&variant=b
?pack=p04&variant=a   ?pack=p04&variant=b
?pack=p05&variant=a   ?pack=p05&variant=b
```

Each phone participant sees 100 thumbnails. Exact cohort balance gives each
thumbnail 20 mobile judgments:

```text
100 participants × 10 rounds × 10 thumbnails = 10,000 exposure rows
```

If `variant` is omitted, the app chooses `a` or `b` from the anonymous session
ID. That is acceptable for informal testing but does not guarantee exact
balance. Keep desktop and mobile recruitment counts separate.

Reducing the study to five rounds doubles the required completions to 100
desktop or 200 mobile participants for the same 20 judgments per thumbnail.
Use a new study version whenever rounds, category, or choice-set construction
changes.

## Why the study uses real thumbnails

The behavioral task should show the thumbnail directly. A proxy made only from
color or text would change the thing being measured and could miss faces,
composition, contrast, emotion, novelty, or interactions among them.

Color, OCR, face counts, composition measurements, and vision-model tags belong
in a later feature table. Human first choices remain the target. Before scaling
with automated tags, measure tag agreement on a human-reviewed subset and
version the tagging prompt and model.

## What is recorded

The app creates random participant and session IDs. It records:

- consent time and two coarse profile answers;
- the assigned recruitment pack, device protocol, and mobile variant;
- viewport and screen dimensions, pixel ratio, touch capability, and timezone;
- every displayed opaque stimulus ID and its randomized position;
- the selected stimulus, position, response time, preload time, and input type;
- session start and completion times.

It does not ask for a name or email, access a webcam, or add an IP address or
browser user-agent to the research event. Vercel can still process ordinary
network metadata in platform logs.

The consent screen is a product safeguard, not a substitute for any ethics or
institutional review required by a course, school, or publication.

## Saving data without a database

Each event follows this path:

```text
choice
  -> localStorage immediately
  -> POST /api/events
  -> private Vercel Blob JSON object
```

Vercel Blob is object storage, not a relational database. Stable event paths
make retries idempotent:

```text
first-look-study/{studyVersion}/{sessionId}/{eventId}.json
```

The start event uploads when the participant begins. Every trial event uploads
immediately after that answer, so an incomplete participant still contributes
the answers already submitted. Completion only adds a final
`session_completed` event. The browser also retries unsynced events when the
participant resumes or the connection comes back online.

`trials.csv` marks whether each row belongs to a completed session. Use
completed sessions for the primary analysis. Keep incomplete sessions for
dropout diagnostics and a predeclared sensitivity analysis rather than mixing
them into the main target without accounting for unequal exposure.

The API validates the study version, pack, grid membership, item order, event
shape, presentation protocol, origin, and payload size before writing. It does
not copy request headers into the research event.

If `BLOB_READ_WRITE_TOKEN` is absent, the API returns a deliberate
`browser-only` response. The browser copy and downloadable JSON still work,
which is useful for local testing. Do not recruit remote participants in that
mode unless there is a separate process for collecting every download.

### Why Neon is not needed yet

Private Blob is enough for a 50 to 100 participant pilot because writes are
small, idempotent, and append-like. Add a relational database only when the
study needs live cohort quotas, authenticated participant links, cross-device
resume, atomic server-side session state, or a real-time operations dashboard.
Adding Neon now would create schema, migration, connection, and privacy work
without improving the recorded label.

## Build the blinded stimulus set

From the repository root:

```bash
uv run python scripts/build_attention_study_set.py
```

The builder reproducibly samples 500 thumbnails across the available education
channels, removes exact image duplicates, constructs channel-distinct grids,
splits each grid into two fixed mobile variants, creates five balanced packs,
and exports 384 by 216 WebP assets.

It writes:

- `attention-study/public/stimuli/first-look-education-v2/`: deployable images;
- `attention-study/src/data/study-manifest.json`: deployable opaque manifest;
- `artifacts/study/first-look-education-v2-source-map.json`: private source map.

The source map contains video IDs, channel IDs, and titles for later analysis.
It is outside the standalone Vercel project root and is ignored by Git.

## Run locally

```bash
pnpm install
pnpm --dir attention-study dev
```

Open `http://localhost:3001`. Use
`http://localhost:3001/?pack=p01` to test desktop assignment or
`http://localhost:3001/?pack=p01&variant=a` on a portrait phone.

To test real storage locally, link only the standalone project and pull its
development environment into `attention-study/.env.local`:

```bash
cd attention-study
vercel link
vercel env pull .env.local
pnpm dev
```

## Deploy as a separate Vercel app

Create two Vercel projects from the same repository:

- Thumbnail Signal analyzer: Root Directory `web`
- First Look study: Root Directory `attention-study`

For the First Look project:

1. Keep the detected framework as Next.js.
2. Create a Vercel Blob store with **Private** access and connect it only to
   the First Look project.
3. Confirm `BLOB_READ_WRITE_TOKEN` exists in Production and Preview.
4. Deploy and complete one test session with a pack URL.
5. Verify that private objects appear under `first-look-study/` before
   recruiting participants.

Never commit or paste the Blob token into source code. If it is exposed, rotate
it in Vercel and replace the project environment variable before recruitment.

The app never writes durable data to a Vercel Function filesystem.

## Export for analysis

Pull the First Look environment locally, then run:

```bash
pnpm --dir attention-study study:export
```

The exporter creates a timestamped directory under
`artifacts/study/exports/` containing:

- `events.ndjson`: complete server-received event envelopes;
- `trials.csv`: one row per human choice, including completion, pack, protocol,
  mobile variant, and choice-set fields;
- `summary.json`: event, complete and incomplete session, protocol, variant,
  malformed, and pack counts.

Override the output directory when needed:

```bash
pnpm --dir attention-study study:export -- \
  --output ../artifacts/study/my-export
```

Before analysis, check pack and mobile-variant balance, completion,
response-time outliers, and missing events. Keep all repeated rows for a
thumbnail in the same split.

## ML-ready targets

The pilot supports two clear supervised demonstrations:

- **Classification:** predict whether a thumbnail exposure is selected within
  its displayed choice set.
- **Regression:** aggregate to one row per thumbnail and predict selection
  share from 0 to 1.

Treat the grid and protocol as context. A desktop share means a thumbnail won
against 19 fixed distractors; a mobile share means it won against nine. Neither
is a universal attention score, and the two shares should not be pooled as if
they were interchangeable. For exposure-level classification, use grouped
cross-validation so repeated rows from the same thumbnail cannot cross train
and test. For thumbnail-level regression, prefer grouping by source channel
and report uncertainty. Compare against simple baselines before adding
vision-agent features.
