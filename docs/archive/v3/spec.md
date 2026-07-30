# Thumbnail Signal — Definitive Autonomous Development Specification

> **Archived duplicate.** This generic-path copy records the V3.2 specification.
> The checksum-sealed release copy remains at
> `../../../thumbnail-signal-spec-v3.2.md`.

**Version:** 3.2  
**Status:** normative and standalone  
**Supersedes:** v3.0 and v3.1 in full  
**Primary executor:** Gemini-class autonomous coding agent, including the current supported Gemini/Antigravity coding surface  
**Runtime target:** Apple M3 Pro for research; Hugging Face Spaces CPU Basic for inference; Vercel for the web application  
**Deliverables:** reproducible data pipeline, research notebooks and reports, trained release artifacts, FastAPI service, Next.js application, tests, deployment automation, and production smoke validation  
**Last verified against platform documentation:** 2026-07-25

---

## 0. Authority and interpretation

This document is the single source of truth. An implementation is conforming only when it satisfies this document and its automated acceptance tests.

The executor must not:

- consult v3.0 or v3.1 to fill gaps;
- silently replace a specified technology or threshold;
- tune a gate after seeing held-out results;
- invent a new category, feature, or product claim;
- skip a failed stage and continue as if it passed;
- edit generated evidence to make a gate pass;
- expose secrets in code, logs, notebooks, reports, or frontend bundles.

If implementation reality conflicts with this specification, the executor follows §31, writes a structured open question, and pauses only the affected branch.

### 0.1 Meaning of “fully autonomous”

After the one-time bootstrap in §3, one command must be able to:

1. validate credentials and policy approval;
2. create or refresh the channel catalog;
3. collect YouTube metadata and thumbnails;
4. construct cohorts and labels;
5. extract and cache features;
6. create immutable evaluation splits;
7. train baselines and neural candidates;
8. run leakage, robustness, calibration, and utility gates;
9. select the simplest qualifying release;
10. generate model cards, notebooks, charts, methodology data, and story findings;
11. build and test the FastAPI service;
12. build and test the Next.js application;
13. deploy the service and web application;
14. configure secrets and service-to-service authentication;
15. run production smoke tests;
16. write a final run report containing evidence for every stage.

The command is:

```bash
make autonomous
```

The equivalent explicit command is:

```bash
uv run tsctl run --config config/project.yaml --through production-smoke --resume
```

### 0.2 Unavoidable human bootstrap

No agent can lawfully or technically create the user's external accounts, accept legal terms on the user's behalf, or obtain credentials without authorization. These are the only required human prerequisites:

1. Create/choose a Google Cloud project and YouTube Data API key.
2. Accept the applicable YouTube advanced derived-metrics terms and complete any required analytics/audit approval.
3. Create/choose a Hugging Face account and Space namespace.
4. Create/choose a Vercel account/project.
5. Provide the secrets listed in §3.3.
6. Set `approval_status: approved` and record the real approval reference in `config/compliance.yaml`.

After those prerequisites exist, the build and run are autonomous.

### 0.3 Product truth

The project asks:

> Do visual and textual properties predict whether a long-form video belongs to the strong rather than weak performers on an unseen channel, after performance labels are constructed within that channel and duration format?

It does not predict:

- view count;
- impression click-through rate;
- watch time;
- revenue;
- causal improvement from changing a thumbnail.

The public product describes correlations in the user's channel. It never promises causal lift.

---

## 1. Product modes and release branches

### 1.1 Research branch

Always built after compliance approval. Produces:

- catalog and data-quality reports;
- executed notebooks;
- baseline and model results;
- split, leakage, calibration, and robustness evidence;
- checksum-sealed release or predictive-failure report;
- methodology and story data.

### 1.2 Diagnostic product branch

Built even when the predictive model fails. It provides:

- channel history scan;
- eligible-video counts and data window;
- top-versus-bottom descriptive feature comparison;
- ruler visualization using observed channel videos when scores are available;
- honest limitations and abstention.

It does not score a new candidate when the predictive release gate fails.

### 1.3 Predictive product branch

Enabled only when all predictive release gates pass. It provides:

- candidate placement on the channel's empirical score ruler;
- pairwise comparison when the pairwise gate also passes;
- channel-level and candidate-level abstention;
- non-causal observations.

### 1.4 Branch behavior

| Condition | Research | Diagnostic | Candidate score | Pairwise compare |
|---|---:|---:|---:|---:|
| Compliance G0 fails | blocked | blocked | blocked | blocked |
| Data/split/leakage gate fails | report failure | blocked | blocked | blocked |
| Predictive utility fails | complete | enabled | disabled | disabled |
| Predictive passes, pairwise fails | complete | enabled | enabled | always `too_close` with explanation |
| All release gates pass | complete | enabled | enabled | enabled |

---

## 2. Categories and supported research population

Category is a research stratum. It is not an input to the primary production model, not a user control, and not required at live inference.

### 2.1 Core training categories

The primary model trains on these eight categories:

1. `gaming`
2. `food_cooking`
3. `vlog_entertainment`
4. `education_explainer`
5. `tech_reviews`
6. `beauty_fashion`
7. `fitness_wellness`
8. `business_finance`

### 2.2 External transfer categories

These categories are collected and evaluated but excluded from all fitting and model selection:

9. `travel`
10. `news_commentary`

They test whether the learned representation transfers to visually plausible but distribution-shifted channels. `news_commentary` is expected to contain strong topic and timeliness confounding; that is why it is a stress category.

### 2.3 Excluded categories

The autonomous catalog excludes:

- children/family content;
- official artist/music-label channels;
- sports-only channels;
- television/movie clip archives;
- news re-upload aggregators;
- Shorts-first channels;
- channels dominated by livestream archives;
- channels whose category assignment is ambiguous under §7.6.

The exclusions reduce format, rights, safety, and audience complications. They are not claims about channel quality.

### 2.4 Catalog targets

| Stratum | Target accepted channels | Hard minimum after all filters |
|---|---:|---:|
| Each core category | 75 | 50 |
| Each transfer category | 50 | 35 |
| Core total | 600 | 400 |
| Transfer total | 100 | 70 |

Per core category, the final accepted catalog must include at least:

- 8 micro channels: `<10,000` subscribers;
- 12 small channels: `10,000–99,999`;
- 12 mid channels: `100,000–999,999`;
- 6 large channels: `>=1,000,000`;
- no more than 20% with hidden/unknown subscribers;
- at least 20 channels whose observed title language is Tagalog/Taglish;
- at least 30 channels with `country=PH` when the API field is present.

If a target is not reached, the pipeline may continue when the hard minimum passes. It records the shortfall. If a hard minimum fails after three discovery cycles, it pauses under §31.

### 2.5 Live supported population

Because the production model is category-free, a live channel is not rejected solely for lacking one of the ten labels. It is eligible only when:

- its feature distribution passes the OOD gate;
- it has enough eligible long-form videos;
- the global model aligns with its observed top/bottom history;
- its dispersion and feature quality pass.

---

## 3. Compliance, credentials, and bootstrap

### 3.1 Compliance Gate G0

`config/compliance.yaml` must contain:

```yaml
youtube:
  approval_status: approved
  approval_reference: "real external reference"
  approved_use_case: analytics_reporting
  derived_metrics_amendment_accepted: true
  statistical_data_storage_approved: true
  approved_at: "YYYY-MM-DD"
  approved_by: "account owner"
  raw_data_max_age_days: 30
  attribution_required: true
privacy:
  policy_url: "https://..."
  deletion_contact: "mailto:..."
deployment:
  commercial_use: false
  vercel_plan: hobby
  huggingface_visibility: public
```

Rules:

- Placeholder values fail G0.
- `commercial_use: true` with `vercel_plan: hobby` fails G0.
- A raw-data age above the approved limit fails G0.
- The agent never changes approval fields from false/pending to approved.

### 3.2 Current policy basis

The project uses an analytics-derived score and autonomous content categorization. These require the applicable YouTube derived-metrics approval path. The implementation must retain links to:

- https://developers.google.com/youtube/terms/derived-metrics-policy
- https://developers.google.com/youtube/terms/developer-policies
- https://developers.google.com/youtube/v3/guides/quota_and_compliance_audits

This specification is a technical control, not legal advice.

### 3.3 Required secrets

Store local secrets in `.env.local`, gitignored:

```dotenv
YOUTUBE_API_KEY=
HF_TOKEN=
HF_SPACE_ID=owner/thumbnail-signal-api
VERCEL_TOKEN=
VERCEL_ORG_ID=
VERCEL_PROJECT_ID=
```

During `make bootstrap`, the orchestrator generates `SPACE_SHARED_SECRET` using
32 cryptographically random bytes when `.secrets/space_shared_secret` does not
exist. The file is mode `0600`, resides on the encrypted workspace volume, and
is gitignored. Later runs reuse it. Deployment writes it to:

- Hugging Face Space secret `SPACE_SHARED_SECRET`;
- Vercel encrypted environment variable `SPACE_SHARED_SECRET`.

It never prints the value.

Rotation is a separate `make rotate-service-secret` operation. It performs a
two-secret overlap: deploy the Space accepting old and new secrets, deploy
Vercel signing with the new secret, verify smoke tests, then remove the old
secret. Ordinary deployments never rotate it.

After the Space is created, the deployer records its returned runtime URL and
writes it to the server-only Vercel environment variable `SPACE_BASE_URL`. It is
not prefixed `NEXT_PUBLIC_`.

Optional:

```dotenv
SENTRY_DSN_API=
NEXT_PUBLIC_SENTRY_DSN=
GITHUB_TOKEN=
```

### 3.4 Bootstrap commands

```bash
make doctor
make bootstrap
make autonomous
```

`make doctor` is read-only. It checks:

- macOS/Apple Silicon or supported Linux;
- Python 3.12;
- Node.js 22;
- pnpm 10;
- uv;
- git;
- Docker;
- sufficient disk: 40 GB free;
- secrets present without printing them;
- external CLIs authenticated;
- compliance file valid.

`make bootstrap`:

- creates `.venv`;
- installs from `uv.lock`;
- installs web dependencies from `pnpm-lock.yaml`;
- downloads pinned model files;
- verifies model SHA-256 values;
- builds the Gemini sandbox image;
- initializes `.state/run.db`;
- performs no corpus collection.

---

## 4. Technology decisions

### 4.1 Python

- Python: `>=3.12,<3.13`
- Dependency manager: `uv`
- API: FastAPI
- Validation: Pydantic v2
- Data frames/storage: Polars and PyArrow/Parquet
- ML: PyTorch
- Classical models: scikit-learn and LightGBM
- Images: Pillow and OpenCV headless
- OCR: `rapidocr==3.9.1` with ONNX Runtime and bundled PP-OCRv6 small models
- Language identification: `fasttext-wheel` with the locked `lid.176.ftz` model
- Notebooks: JupyterLab, nbclient, and Jupytext
- Tests: pytest, hypothesis, pytest-asyncio

The first successful bootstrap resolves exact transitive versions into `uv.lock`. CI and deployment install only from that lock.

### 4.2 Web

- Node.js 22.x
- pnpm 10.x
- Next.js App Router
- TypeScript strict mode
- Tailwind CSS
- Recharts
- Framer Motion
- Zod
- Vitest and Testing Library
- Playwright
- axe-core

Exact versions are locked in `pnpm-lock.yaml`.

### 4.3 Frozen encoders

Image:

- model ID: `openai/clip-vit-base-patch32`
- output: 512 dimensions
- frozen
- revision resolved to an immutable commit during bootstrap and stored in `config/model-lock.json`.

Title and OCR text:

- model ID: `intfloat/multilingual-e5-small`
- output: 384 dimensions
- frozen
- inputs prefixed with `query: `
- revision resolved and locked during bootstrap.

The multilingual text encoder is intentionally separate from the CLIP image encoder. The model learns the interaction in the projected head.

Language identification:

- model: fastText `lid.176.ftz`;
- used only for catalog balance and evaluation slices;
- never a production-model feature;
- file SHA-256 stored in `config/model-lock.json`.

### 4.4 Face detector

- OpenCV DNN Res10 SSD Caffe model
- files and checksums stored in `config/model-lock.json`
- confidence threshold `0.50`
- NMS threshold `0.30`

User copy says “detected faces,” never “faces,” because this is an imperfect detector.

### 4.5 Training hardware

- preferred: PyTorch MPS
- fallback: CPU
- deployment: CPU

Every release must pass CPU/MPS score parity.

### 4.6 Hosting

- FastAPI: Hugging Face Docker Space, CPU Basic
- Web: Vercel
- Default cache/job store: bounded in-process SQLite plus in-memory LRU; ephemeral across Space replacement
- No required paid database

If `commercial_use: true`, Vercel Hobby is forbidden.

---

## 5. Repository structure

```text
thumbnail-signal/
├── GEMINI.md
├── spec.md
├── README.md
├── Makefile
├── pyproject.toml
├── uv.lock
├── .python-version
├── package.json
├── pnpm-lock.yaml
├── pnpm-workspace.yaml
├── config/
│   ├── project.yaml
│   ├── compliance.yaml
│   ├── discovery.yaml
│   ├── category_lexicons.yaml
│   ├── cohorts.yaml
│   ├── features.yaml
│   ├── model.yaml
│   ├── gates.yaml
│   └── model-lock.json
├── src/thumbnail_signal/
│   ├── cli.py
│   ├── orchestration/
│   │   ├── dag.py
│   │   ├── state.py
│   │   ├── stages.py
│   │   └── evidence.py
│   ├── discovery/
│   │   ├── queries.py
│   │   ├── classify.py
│   │   ├── balance.py
│   │   └── catalog.py
│   ├── collect/
│   │   ├── youtube.py
│   │   ├── quota.py
│   │   ├── metadata.py
│   │   ├── thumbnails.py
│   │   └── retention.py
│   ├── data/
│   │   ├── schemas.py
│   │   ├── eligibility.py
│   │   ├── cohorts.py
│   │   ├── labels.py
│   │   └── splits.py
│   ├── features/
│   │   ├── canonicalize.py
│   │   ├── image.py
│   │   ├── title.py
│   │   ├── ocr.py
│   │   ├── faces.py
│   │   ├── embeddings.py
│   │   └── registry.py
│   ├── models/
│   │   ├── baselines.py
│   │   ├── scorer.py
│   │   ├── train.py
│   │   ├── pairwise.py
│   │   ├── calibrate.py
│   │   └── select.py
│   ├── evaluation/
│   │   ├── metrics.py
│   │   ├── bootstrap.py
│   │   ├── permutation.py
│   │   ├── confounds.py
│   │   ├── ood.py
│   │   └── gates.py
│   ├── profile/
│   │   ├── window.py
│   │   ├── sample.py
│   │   ├── lift.py
│   │   ├── ruler.py
│   │   └── build.py
│   ├── release/
│   │   ├── manifest.py
│   │   ├── model_card.py
│   │   ├── reports.py
│   │   └── promote.py
│   └── shared/
│       ├── hashing.py
│       ├── logging.py
│       └── time.py
├── apps/
│   ├── api/
│   │   ├── main.py
│   │   ├── auth.py
│   │   ├── jobs.py
│   │   ├── worker.py
│   │   ├── schemas.py
│   │   ├── errors.py
│   │   ├── Dockerfile
│   │   └── README.md
│   └── web/
│       ├── app/
│       ├── components/
│       ├── lib/
│       ├── public/
│       ├── tests/
│       └── next.config.ts
├── notebooks/
│   ├── 01_discovery.py
│   ├── 02_collection.py
│   ├── 03_cohorts_and_labels.py
│   ├── 04_features.py
│   ├── 05_baselines.py
│   ├── 06_training.py
│   ├── 07_evaluation.py
│   └── 08_findings_and_story.py
├── tests/
│   ├── unit/
│   ├── property/
│   ├── integration/
│   ├── golden/
│   ├── release/
│   ├── security/
│   └── e2e/
├── data/
│   ├── raw/
│   ├── staged/
│   ├── processed/
│   └── features/
├── artifacts/
│   ├── candidates/
│   ├── releases/
│   └── reports/
├── docs/
│   ├── implementation-status.yaml
│   ├── runbook.md
│   ├── architecture.md
│   ├── decisions/
│   └── open-questions/
├── infra/
│   ├── huggingface/
│   ├── vercel/
│   └── scripts/
└── .github/workflows/
    ├── ci.yml
    ├── release-validation.yml
    └── retention.yml
```

Rules:

- Notebooks import from `src/`; no business logic lives only in notebooks.
- Notebook `.py` files use Jupytext percent format and are converted/executed automatically.
- `data/`, `.state/`, and candidate artifacts are gitignored.
- A release directory is immutable after promotion.

---

## 6. Autonomous orchestrator

### 6.1 DAG

The orchestrator uses this exact stage order:

```text
doctor
bootstrap-check
compliance
discover
catalog-validate
collect-metadata
expire-raw-data
build-cohorts
collect-thumbnails
canonicalize
extract-hand
extract-ocr
extract-embeddings
feature-validate
create-splits
train-baselines
train-neural
train-pairwise
evaluate
run-gates
select-release
generate-notebooks
generate-method-data
build-api
test-api
build-web
test-web
local-e2e
deploy-api
deploy-web
production-smoke
final-report
```

### 6.2 State

State is stored in `.state/run.db` using SQLite. Each stage record contains:

- run ID;
- stage name;
- status;
- input hashes;
- output hashes;
- start/end timestamps;
- attempt number;
- error class;
- evidence paths;
- code commit;
- config hash.

Statuses:

```text
pending
running
succeeded
skipped_by_branch
retryable_failed
failed_gate
blocked_human
cancelled
```

### 6.3 Idempotency

A stage is skipped only when:

- its prior status is `succeeded`;
- all declared output files exist;
- output hashes match;
- input/config/code hashes match.

Otherwise it reruns into a temporary directory and atomically promotes outputs after validation.

### 6.4 Retry policy

- network timeout/5xx: three attempts, exponential backoff with jitter;
- rate limit/quota: persist state and resume after the documented reset;
- corrupt remote image: one retry, then mark unavailable;
- deterministic validation failure: no retry;
- missing credential/approval: `blocked_human`;
- deployment provider transient failure: three attempts.

### 6.5 Branch continuation

A predictive `failed_gate` does not abort the entire run. It:

1. writes `artifacts/reports/predictive_failure.json`;
2. selects `diagnostic_only` release mode;
3. skips candidate-score and pairwise enablement;
4. continues through diagnostic app deployment.

Data integrity, leakage, compliance, and security failures stop both product branches.

### 6.6 Evidence

Every stage produces:

```text
artifacts/reports/runs/<run_id>/<stage>.json
```

The JSON conforms to `StageEvidence`:

```json
{
  "run_id": "uuid",
  "stage": "create-splits",
  "status": "succeeded",
  "started_at": "RFC3339",
  "finished_at": "RFC3339",
  "inputs": [{"path": "...", "sha256": "..."}],
  "outputs": [{"path": "...", "sha256": "..."}],
  "metrics": {},
  "warnings": [],
  "code_commit": "...",
  "config_sha256": "..."
}
```

---

## 7. Autonomous channel discovery

Discovery uses only the YouTube Data API. It does not scrape search-result HTML or undocumented pages.

### 7.1 Search quota

As of this specification, `search.list` has a separate default quota of 100 calls/day and costs one unit in that bucket. The pipeline reserves ten calls and uses at most 90 per UTC/PT quota day as reported by Google.

### 7.2 Fixed query plan

One discovery cycle makes 66 calls:

- six channel searches for each of eight core categories: 48;
- four channel searches for each of two transfer categories: 8;
- one recent-video search for each of ten categories: 10.

Each call requests at most 50 results and only the first page. Parameters:

```yaml
regionCode: PH
safeSearch: moderate
maxResults: 50
```

Channel searches use `type=channel`, `order=relevance`. Recent-video searches use `type=video`, `order=date`, and `publishedAfter` equal to 180 days before discovery.

### 7.3 Query strings

`config/discovery.yaml` contains exactly:

```yaml
gaming:
  - "gaming Philippines"
  - "Pinoy gaming"
  - "mobile gaming Philippines"
  - "game review Tagalog"
  - "esports Philippines"
  - "gaming tutorial Filipino"
food_cooking:
  - "Filipino cooking"
  - "Pinoy recipes"
  - "food vlog Philippines"
  - "lutong bahay"
  - "baking Philippines"
  - "restaurant review Philippines"
vlog_entertainment:
  - "Pinoy vlog"
  - "Philippines lifestyle vlog"
  - "daily vlog Tagalog"
  - "comedy vlog Philippines"
  - "entertainment creator Philippines"
  - "family lifestyle vlog Philippines"
education_explainer:
  - "educational channel Philippines"
  - "Tagalog explainer"
  - "science Philippines channel"
  - "math tutorial Philippines"
  - "history Philippines explainer"
  - "study tips Philippines"
tech_reviews:
  - "tech review Philippines"
  - "gadget review Philippines"
  - "Tagalog tech"
  - "smartphone review Philippines"
  - "PC build Philippines"
  - "software tutorial Philippines"
beauty_fashion:
  - "beauty vlog Philippines"
  - "makeup tutorial Filipino"
  - "skincare Philippines"
  - "fashion Philippines vlog"
  - "beauty review Tagalog"
  - "style tips Philippines"
fitness_wellness:
  - "fitness Philippines"
  - "workout Tagalog"
  - "wellness Philippines"
  - "running Philippines channel"
  - "home workout Filipino"
  - "nutrition Philippines"
business_finance:
  - "business Philippines channel"
  - "finance Tagalog"
  - "personal finance Philippines"
  - "entrepreneur Philippines"
  - "stock market Philippines"
  - "career advice Philippines"
travel:
  - "travel Philippines vlog"
  - "Pinoy travel"
  - "Philippines destinations"
  - "budget travel Filipino"
news_commentary:
  - "news commentary Philippines"
  - "current events Tagalog"
  - "Philippines analysis channel"
  - "public affairs Philippines"
```

For the recent-video call, use the first query for each category.

### 7.4 Candidate enrichment

Deduplicate candidate channel IDs, then fetch:

- `channels.list(part=snippet,statistics,contentDetails)`;
- up to 50 newest uploads via the uploads playlist;
- `videos.list(part=snippet,contentDetails,statistics,status)` for those IDs.

### 7.5 Candidate rejection

Reject a candidate when:

- channel unavailable/terminated;
- `videoCount < 25`;
- fewer than five uploads in the last 24 months;
- over 50% of the newest 50 videos are `<=180s`;
- over 50% are livestream/upcoming/archive indicators;
- title/description matches exclusion lexicons for music labels, clip archives, kids-only, or re-upload aggregators;
- it lacks any qualifying closed-year-duration cohort after full collection;
- category confidence fails §7.6.

### 7.6 Deterministic category classifier

No LLM assigns categories.

For candidate `c` and category `k`:

```text
score(c,k) =
  0.50 * query_provenance_share(c,k)
  + 0.30 * official_category_share(c,k)
  + 0.20 * lexical_video_share(c,k)
```

- `query_provenance_share`: fraction of discovery hits for the channel attributed to category `k`.
- `official_category_share`: fraction of the latest 50 videos whose YouTube category ID maps to `k` in `config/category_lexicons.yaml`; ambiguous official categories contribute zero.
- `lexical_video_share`: fraction of latest titles/descriptions matching at least one category lexicon term.

The only non-ambiguous YouTube category mappings are:

```yaml
"19": travel
"20": gaming
"23": vlog_entertainment
"24": vlog_entertainment
"25": news_commentary
"27": education_explainer
"28": tech_reviews
```

Every other YouTube category ID contributes zero to `official_category_share`.

Lexical matching uses lowercased Unicode-NFKC text, Unicode word boundaries for
single tokens, and normalized substring matching for phrases. The exact initial
lexicons are:

```yaml
gaming:
  [game, gaming, gameplay, esports, mlbb, valorant, minecraft, roblox,
   walkthrough, speedrun]
food_cooking:
  [recipe, cooking, cook, kitchen, restaurant, baking, bake, luto, lutong,
   pagkain, sarap, ulam]
vlog_entertainment:
  [vlog, daily vlog, lifestyle, comedy, challenge, entertainment, prank,
   reaction, storytime]
education_explainer:
  [explain, explainer, tutorial, lesson, learn, science, math, history, aral,
   reviewer, lecture]
tech_reviews:
  [tech, technology, gadget, smartphone, laptop, computer, software, review,
   unboxing, pc build]
beauty_fashion:
  [makeup, beauty, skincare, fashion, outfit, cosmetic, style, haircare,
   fragrance]
fitness_wellness:
  [workout, fitness, exercise, gym, running, nutrition, wellness, training,
   cardio, strength]
business_finance:
  [business, finance, money, investing, investment, stock, career,
   entrepreneur, negosyo, ipon, budgeting]
travel:
  [travel, tour, destination, trip, hotel, flight, itinerary, gala, biyahe,
   backpacking]
news_commentary:
  [news, current events, analysis, commentary, public affairs, balita, ulat,
   headlines, interview]
```

Exclusion lexicons are also exact:

```yaml
kids_only:
  [nursery rhyme, kids songs, toddler learning, baby songs]
music_label:
  [official music video, official lyric video, record label, vevo]
clip_archive:
  [full episode, tv clips, movie clips, teleserye clips, compilation channel]
sports_archive:
  [full match, game replay, sports highlights, fight replay]
```

Accept assignment only when:

```text
best_score >= 0.65
best_score - second_score >= 0.15
```

Otherwise reject as `ambiguous_category`.

The classifier's category is additive research metadata, not a claim that YouTube assigned that category.

### 7.7 Language stratum

Run fastText language identification on each of the latest 50 normalized titles.
A title is Tagalog/Taglish when either:

- fastText predicts `tl` with probability `>=0.50`; or
- it contains at least two tokens from this fixed function-word lexicon:

```text
ang mga ng sa para paano bakit ito natin namin ko mo niya isang walang may
kapag dahil pero lang talaga ngayon dito doon gusto ginawa
```

Channel stratum:

- `tl_mixed`: at least 20% of titles are Tagalog/Taglish;
- `en`: fewer than 20% are Tagalog/Taglish and at least 60% are predicted `en`
  with probability `>=0.50`;
- `other`: one non-`en`/non-`tl` language accounts for at least 40% of titles
  with probability `>=0.50`;
- `unknown`: otherwise.

The stratum is used only for catalog balance and evaluation reporting.

### 7.8 Catalog balancing

From accepted candidates, the balancing algorithm:

1. sorts by category score descending;
2. selects required subscriber-band minimums;
3. selects Tagalog/Taglish and PH minimums;
4. fills remaining slots by deterministic hash order of `channel_id + discovery_run_id`;
5. caps unknown subscriber bands at 20%;
6. writes `config/generated/channels.yaml`.

Discovery may run up to three cycles on successive quota days. Existing accepted channels remain unless they fail current eligibility.

### 7.9 Catalog report

Generate:

- candidate/accepted/rejected counts;
- every rejection reason;
- category and band distributions;
- country/language distributions;
- query contribution;
- duplicate rate;
- catalog version and hashes.

---

## 8. YouTube metadata collection

### 8.1 Walk

For each accepted channel:

1. resolve uploads playlist from `channels.list`;
2. walk playlist newest-first;
3. stop after 500 items or after reaching the earliest year needed for two qualifying closed cohorts plus one extra year;
4. batch IDs by 50 into `videos.list`;
5. save raw responses before parsing;
6. parse to the canonical schema.

### 8.2 Quota accounting

For `N` scanned videos:

```text
ordinary_units = 1 + ceil(N/50) + ceil(N/50)
```

All attempts, including failures, enter the estimated ledger. Stop ordinary calls when the remaining estimated daily reserve is below 500 units. Resume after quota reset.

The application never claims that an API response reveals the true remaining quota; the Google Cloud Console is authoritative.

### 8.3 Canonical `VideoRecord`

```yaml
video_id: string
channel_id: string
title: string
description: string
published_at: UTC datetime
duration_seconds: positive integer
view_count: nonnegative integer
like_count: nullable nonnegative integer
comment_count: nullable nonnegative integer
youtube_category_id: nullable string
live_broadcast_content: none|live|upcoming
privacy_status: public
thumbnail_candidates:
  maxres: {url, width, height} | null
  standard: {url, width, height} | null
  high: {url, width, height} | null
  medium: {url, width, height} | null
fetched_at: UTC datetime
raw_object_sha256: string
```

Unknown/hidden fields remain null. Do not impute counts.

### 8.4 Raw storage

- gzip JSONL partitioned by collection run and channel;
- directory permissions `0700`, on a FileVault-enabled macOS volume or a
  verified encrypted Linux volume; `make doctor` blocks collection when it
  cannot verify encrypted-at-rest storage;
- no raw data in git;
- `expires_at = fetched_at + approved raw_data_max_age_days`;
- retention stage deletes expired raw objects only after derived data and manifests pass validation;
- deletion writes a tombstone with path hash, not content.

---

## 9. Eligibility, duration, cohorts, and labels

### 9.1 Long-form rule

All videos with `duration_seconds <= 180` are excluded.

This is deliberately conservative. It removes eligible three-minute Shorts and may also remove short horizontal videos. The methodology page reports this.

Also exclude:

- live/upcoming videos and livestream archives identified by metadata/lexicon;
- unreadable/missing thumbnails;
- `view_count < 100`;
- missing title;
- non-public/deleted video;
- duplicate ID;
- unavailable collection timestamp.

### 9.2 Duration bands

Every video is assigned exactly one band:

```text
short_longform: 181–600 seconds
standard:       601–1800 seconds
long:           1801+ seconds
```

The label cohort is:

```text
channel_id × calendar_year × duration_band
```

This replaces subjective bimodality detection.

### 9.3 Closed-year rule

The year end must be at least 365 days before `fetched_at`.

Use at most the two newest qualifying closed years per channel. A cohort needs at least 24 eligible videos before labeling.

### 9.4 Dispersion

Compute:

```text
dispersion = IQR(log1p(view_count))
```

Reject cohorts with `dispersion < 0.50`.

### 9.5 Tercile labels

Within a cohort:

1. sort ascending by `view_count`;
2. compute nominal bottom/top tercile boundaries;
3. when a view-count tie crosses either boundary, drop all items in that boundary tie;
4. bottom tercile receives `y=0`;
5. top tercile receives `y=1`;
6. middle is excluded;
7. require at least eight items per class after tie removal.

Cap each class at 50 items per cohort. When a class exceeds 50, select 50 evenly spaced rank positions including both endpoints. This is deterministic.

### 9.6 Balance and weights

Each training row receives:

```text
sample_weight =
  1 / (
    number_of_selected_cohorts_for_channel
    * number_of_rows_in_cohort_class
    * 2
  )
```

Normalize weights to mean 1 in the training fold. This makes each channel and class contribute equally.

### 9.7 Age audit

For each cohort, fit a univariate logistic regression using only `video_age_days` with leave-one-out predictions.

Reject the cohort when both are true:

```text
age_auc > 0.55
95% bootstrap interval excludes 0.50
```

Use 1,000 bootstrap resamples within the cohort. There is no post-hoc remediation; rejected cohorts remain rejected.

### 9.8 Separation sensitivity

Create tercile, quartile, and decile top/bottom label variants with the same tie rule. The primary model uses terciles. Other variants are evaluation-only and never affect selection.

---

## 10. Thumbnail acquisition and canonicalization

### 10.1 Download scope

Download thumbnails only for the union of:

- selected tercile rows;
- golden/diagnostic samples;
- live profile samples.

Do not download every middle-tercile training image.

### 10.2 Source order

Use API-provided candidates:

1. `maxres`
2. `standard`
3. `high`
4. `medium`

For each candidate:

- allow only HTTPS and approved YouTube image hosts;
- timeout 10 seconds;
- maximum encoded size 8 MB;
- require image content type;
- decode before accepting;
- validate declared versus decoded dimensions.

### 10.3 Canonicalization

1. Apply EXIF orientation.
2. Convert to sRGB/RGB.
3. Reject animation.
4. Reject decoded dimensions over 8,000×8,000 or 32 million pixels.
5. For 16:9 input, use the full image.
6. For 4:3 `standard/high`, take the centered crop with height `width * 9 / 16`.
7. Reject any other aspect ratio outside `1.30–1.90` as ambiguous.
8. Resize to 640×360 using Lanczos.
9. Encode JPEG quality 85, 4:2:0 subsampling, no metadata.
10. Record pixel SHA-256 before JPEG encoding and file SHA-256 after encoding.

### 10.4 Canonical record

```yaml
video_id: string
source_tier: maxres|standard|high|medium
source_declared_size: [w, h]
source_decoded_size: [w, h]
crop_box: [x0, y0, x1, y1]
canonical_size: [640, 360]
canonicalizer_version: "1"
pixel_sha256: string
file_sha256: string
path: string
```

### 10.5 Golden set

At least 100 committed, redistribution-safe fixture images cover:

- all source tiers;
- 16:9 and 4:3;
- EXIF orientation;
- grayscale and alpha;
- corrupt bytes;
- oversized metadata;
- unusual aspect ratios;
- low contrast and letterbox.

Expected accept/reject decisions and hashes are committed.

---

## 11. Feature contract

All features are versioned under `feature_schema_version: 1`.

### 11.1 Image embedding

- canonical RGB image;
- standard model processor;
- CLIP image projection;
- 512 dimensions;
- float32;
- L2 normalize;
- cache by `(pixel_sha256, encoder_revision)`.

### 11.2 Title embedding

- Unicode NFKC;
- collapse whitespace;
- preserve case and punctuation;
- prepend `query: `;
- truncate using the encoder tokenizer;
- 384 dimensions;
- float32;
- L2 normalize;
- cache by `(normalized_text_sha256, encoder_revision)`.

### 11.3 OCR

RapidOCR runs on the canonical 640×360 image.

Normalize recognized text:

- sort boxes by top coordinate, then left coordinate;
- Unicode NFKC;
- collapse whitespace;
- join tokens with one space.

OCR outputs:

- normalized text;
- token strings, confidences, and quadrilateral boxes;
- `ocr_char_count`;
- mean confidence weighted by token length;
- union box area ratio using a rasterized 640×360 mask.

Embed normalized OCR text using multilingual E5 with `query: `. Empty OCR produces a zero vector and `ocr_missing=1`.

If corpus OCR success rate is below 70% or median runtime exceeds 500 ms/image on M3 CPU, the autonomous selector excludes the OCR group from all candidates and records the decision. It does not partially populate training rows.

### 11.4 Face features

Detect after canonicalization:

- `detected_face_count`;
- `largest_detected_face_area_ratio`;
- `face_area_ratio_total`;
- `face_feature_missing=0`.

No biometric identity or attributes are computed.

### 11.5 Exact handcrafted image features

All pixel values are float in `[0,1]`.

1. `mean_luminance`  
   Mean Rec.709 luminance `0.2126R + 0.7152G + 0.0722B`.

2. `rms_contrast`  
   Population standard deviation of luminance.

3. `colorfulness`  
   Hasler–Süsstrunk metric divided by 255.

4. `saturation_mean`  
   Mean HSV saturation.

5. `edge_density`  
   Fraction of pixels marked by Canny on uint8 luminance with thresholds 100 and 200.

6. `text_area_ratio`  
   OCR union-mask area divided by 230,400; zero with `ocr_missing=1`.

7. `detected_face_count`

8. `largest_detected_face_area_ratio`

9. `face_area_ratio_total`  
   Union area of retained face boxes divided by image area.

10. `dominant_hue_sin`

11. `dominant_hue_cos`  
    Circular mean of HSV hue over pixels with saturation `>=0.20`; zero pair and `hue_missing=1` when fewer than 1% of pixels qualify.

12. `color_count`  
    MiniBatchKMeans in CIELAB with `k=8`, seed 1729, on at most 10,000 pixels selected by fixed grid. Count clusters containing at least 5% of sampled pixels.

13. `visual_mass_center_offset`  
    Compute edge-magnitude-weighted centroid. Return Euclidean distance from image center divided by half the image diagonal. Zero with `visual_mass_missing=1` if total weight is zero.

14. `negative_space_ratio`  
    Divide luminance into non-overlapping 16×16 blocks. A block qualifies when luminance standard deviation `<0.03` and Canny edge fraction `<0.02`. Return qualifying pixel fraction.

15. `warm_cool_log_ratio`  
    On pixels with saturation `>=0.20`, warm hue is `[330°,360°) ∪ [0°,60°]`; cool hue is `[150°,270°]`. Return `log((warm+1)/(cool+1))`.

16. `local_contrast_p95`  
    95th percentile of standard deviation across 16×16 luminance blocks.

17. `luminance_entropy`  
    Shannon entropy of a fixed 64-bin luminance histogram divided by `log2(64)`.

Missing flags are part of the handcrafted vector.

### 11.6 Exact title features

Normalize title with Unicode NFKC only; retain original characters.

1. `title_char_count`: Unicode code-point count.
2. `title_word_count`: count of Unicode letter/number token runs.
3. `title_has_number`: any Unicode number.
4. `title_has_question`: contains `?` or `？`.
5. `title_has_bracket`: contains any paired bracket character configured in `features.yaml`.
6. `title_caps_word_count`: tokens with at least two letters whose cased letters are all uppercase.
7. `title_uppercase_ratio`: uppercase cased letters / all cased letters.
8. `title_emoji_count`: Unicode Extended_Pictographic matches.
9. `title_has_superlative`: normalized token match in the versioned English/Tagalog lexicon.
10. `title_exclamation_count`: `!` and `！`, capped at 5.

### 11.7 Scaling and imputation

- Booleans/counts/floats enter one handcrafted vector.
- Fit median imputation on training rows only.
- Append missing flags.
- Fit `RobustScaler(quantile_range=(25,75))` on training rows only.
- Clip scaled values to `[-10,10]`.

### 11.8 Feature cache

Parquet partitioning:

```text
data/features/schema=1/group=<group>/prefix=<first2_video_id>/
```

Each row records video ID, source hashes, encoder/model revisions, extraction time, device, and values.

---

## 12. Splits and evaluation regimes

### 12.1 Primary split

Five outer folds using `StratifiedGroupKFold`:

- group: `channel_id`;
- stratification label: `category + subscriber_band`;
- shuffle: true;
- random state: 1729.

Inside each outer training fold, create three inner folds using the same grouping and seed 1730.

No channel appears in more than one partition of a fold.

### 12.2 Regime A

Outer held-out-channel predictions on the eight core categories. This is primary.

### 12.3 Regime B

Eight leave-one-core-category-out runs. Category is not a model input.

### 12.4 Regime C

Four leave-one-known-subscriber-band-out runs. Unknown band is reported but not a held-out regime.

### 12.5 Regime D

Train/finalize on all eight core categories using only choices made in nested evaluation, then evaluate once on:

- `travel`;
- `news_commentary`.

Transfer results never alter the selected model. They determine supported/OOD language in the methodology.

### 12.6 Immutable split manifest

`artifacts/reports/splits/<dataset_hash>.json` contains every row ID and fold. It is created before model training and never overwritten.

### 12.7 Primary metric

For each held-out channel with both labels:

```text
channel_auc = ROC AUC across that channel's rows
primary_auc = unweighted mean(channel_auc)
```

Use hierarchical bootstrap:

1. resample channels with replacement;
2. within each sampled channel, resample cohorts;
3. compute macro channel AUC;
4. 10,000 repetitions;
5. percentile 95% interval.

### 12.8 Secondary metrics

- median channel AUC;
- pooled ROC AUC;
- pooled PR-AUC;
- Brier score;
- ECE with 10 equal-frequency bins;
- fraction of channels with AUC `>=0.55`;
- results by category, band, language, year, thumbnail tier;
- seed variance.

---

## 13. Baselines and models

### 13.1 Baselines

Run in every outer fold:

- S0: constant class prior;
- S1: smoothed naive log-lift;
- S2: LightGBM handcrafted;
- S3: logistic regression image embedding;
- S4: logistic regression image + title embeddings.

### 13.2 S1

For each handcrafted feature:

- continuous features: 10 quantile bins fitted on training only;
- binary features: two bins;
- counts with fewer than 10 unique values: one bin per value plus overflow;
- additive smoothing alpha `1.0`;
- score is sum of `log(P(bin|top)/P(bin|bottom))`;
- clip individual feature contribution to `[-3,3]`.

The same table feeds descriptive explanations, but explanation copy reports medians/effect sizes rather than claiming model attribution.

### 13.3 Neural candidates

Candidate groups:

- N1: image;
- N2: image + title;
- N3: image + title + handcrafted;
- N4: image + title + OCR + handcrafted, only if OCR passes §11.3.

No category input.

### 13.4 Architecture

For every present embedding group:

```text
Linear(input_dim, 128)
LayerNorm(128)
GELU
Dropout(0.10)
```

Handcrafted:

```text
Linear(hand_dim, 64)
LayerNorm(64)
GELU
```

Concatenate, then:

```text
Linear(concat_dim, 256)
GELU
Dropout(0.25)
Linear(256, 64)
GELU
Dropout(0.10)
Linear(64, 1)
```

Budget: fewer than 500,000 trainable parameters. Encoders are frozen and in evaluation mode.

### 13.5 Training

Defaults:

```yaml
optimizer: AdamW
learning_rate: 0.0003
weight_decay: 0.0001
batch_size: 256
max_epochs: 100
early_stopping_patience: 10
gradient_clip_norm: 1.0
loss: BCEWithLogitsLoss
seeds: [17, 29, 43]
```

Use sample weights from §9.6. Validation metric is macro channel AUC. Restore the epoch with best validation metric.

### 13.6 Hyperparameter search

Only these combinations:

```yaml
learning_rate: [0.0001, 0.0003]
dropout_head: [0.15, 0.25]
weight_decay: [0.0001, 0.001]
```

Evaluate through inner folds using seed 17. Retrain the chosen combination with all three seeds for outer evaluation.

No architecture search.

### 13.7 Candidate selection

1. Rank by inner-fold macro channel AUC.
2. Find candidates within one standard error of the best.
3. Choose the least complex in order:

```text
S1 < S2 < S3 < S4 < N1 < N2 < N3 < N4
```

This selection rule is fixed before outer results.

### 13.8 Calibration

Fit logistic Platt calibration on concatenated inner out-of-fold logits for the selected candidate. Apply unchanged to the outer fold.

The calibrated single-item probability means:

> probability of belonging to the top rather than bottom tercile under the research label definition.

It is never called probability of future success or beat probability.

### 13.9 Pairwise

Train only after the single scorer is selected.

- one top and one bottom item from the same cohort;
- randomize order with seed;
- maximum 20 pairs per cohort;
- balance positional labels to `[0.49,0.51]`;
- use `BCEWithLogits(score_a - score_b, y_pair)`;
- same outer channel folds;
- fit a separate Platt calibrator on inner OOF score differences.

Pairwise release requires §14.9.

---

## 14. Gates

Gates are code in `src/thumbnail_signal/evaluation/gates.py`. Thresholds come from `config/gates.yaml`, committed before held-out predictions.

### 14.1 G0 — compliance

§3 passes.

### 14.2 G1 — catalog and data

- category hard minimums pass;
- band/PH/language constraints pass or only target-level warnings remain;
- raw records validate;
- retention dates exist;
- duplicate video IDs are zero;
- collection error rate below 5%.

### 14.3 G2 — canonicalization

- golden decisions 100%;
- accepted golden pixel hashes 100%;
- production decode failure below 2%;
- fit one-hot logistic regression using only source tier with the primary
  channel-grouped folds; require either OOF AUC `<=0.55` or a hierarchical
  bootstrap interval that includes `0.50`.

If source tier predicts labels, fail data gate; do not feed tier to the model.

### 14.4 G3 — labels and splits

- cohort invariants pass;
- boundary ties handled;
- minimum class counts pass;
- rejected age-contaminated cohorts absent;
- zero channel overlap across folds;
- all fit/preprocessing row IDs are subsets of training IDs.

### 14.5 G4 — feature parity

- handcrafted golden values within feature-specific tolerance;
- CLIP CPU/MPS cosine similarity `>=0.999`;
- E5 CPU/MPS cosine similarity `>=0.999`;
- final scorer CPU/MPS absolute difference `<=1e-4`;
- notebook/service profile score difference `<=1e-5`.

OCR golden requirements:

- normalized text exact for at least 90% of fixtures;
- median box IoU `>=0.90`;
- same success/failure decision 100%.

### 14.6 G5 — label permutation

Run 100 permutations. Shuffle labels within cohort, preserving class counts. Retrain the selected pipeline per permutation using seed 17.

Pass when:

- observed primary AUC exceeds the 99th percentile of permutation AUC;
- permutation mean lies in `[0.48,0.52]`.

### 14.7 G6 — predictive utility

Pass when:

```text
outer macro channel AUC point estimate >= 0.58
lower 95% hierarchical-bootstrap bound > 0.50
```

This is the predictive product gate.

### 14.8 G7 — high-performance audit

When primary AUC `>=0.85`, automatically run:

- perceptual duplicate scan across folds;
- exact title duplicate scan;
- channel/brand relationship review using catalog metadata;
- future timestamp check;
- preprocessing-fit audit;
- target-derived feature audit;
- thumbnail-source and year-only baselines.

Pass only if all audits pass. A high score alone is not a failure.

### 14.9 G8 — calibration

Single scorer:

- ECE `<=0.10`;
- Brier score better than constant prior;
- reliability plot exists.

If calibration fails but G6 passes, candidate percentile scoring may remain enabled; calibrated probability is omitted from every API response.

### 14.10 G9 — pairwise

Pass when:

- macro channel pairwise AUC `>=0.58`;
- lower 95% bound `>0.50`;
- pairwise ECE `<=0.10`;
- positional label mean in `[0.49,0.51]`.

If it fails, `/compare` returns `too_close` for all requests and explains that comparison is unavailable.

### 14.11 G10 — confound report

Produce single-feature OOF results for:

- video age;
- duration;
- subscriber band;
- year;
- thumbnail tier;
- title language;
- category.

Age/source failures are handled earlier. Other associations are reported as markers. They are not automatically erased.

### 14.12 G11 — transfer/OOD

Travel and news results are always reported. They do not fail the core release.

Fit OOD reference on core training features:

- Ledoit–Wolf covariance for each embedding group after PCA to 64 dimensions;
- robust covariance for handcrafted features;
- combined channel distance is the median row distance per group, then maximum group percentile.

Live channel passes OOD when combined percentile `<=99`.

### 14.13 G12 — separation

Generate tercile/quartile/decile AUC with intervals. No strict monotonic gate. The chart and explanation are required.

### 14.14 G13 — security/load

- unsigned, expired, replayed, and tampered API requests rejected;
- queue cap enforced;
- status endpoint remains responsive under a profile job;
- upload limits enforced before decode;
- no secret appears in logs/build artifacts;
- dependency vulnerability scan has no unaccepted critical issue;
- production smoke tests pass.

---

## 15. Release selection and artifacts

### 15.1 Release modes

```text
predictive
diagnostic_only
blocked
```

### 15.2 Release directory

```text
artifacts/releases/<semver>/
  manifest.json
  model.pt
  model_config.json
  scaler.joblib
  imputer.joblib
  calibrator.joblib | null
  pairwise_calibrator.joblib | null
  lift_tables.parquet
  ood/
  model_card.md
  evaluation.json
  gate_results.json
  checksums.sha256
```

### 15.3 Release manifest

Includes:

- semantic version;
- release mode;
- code commit;
- config hash;
- dataset hash;
- catalog hash;
- split hash;
- feature schema;
- exact model revisions/checksums;
- package lock hashes;
- candidate and hyperparameters;
- seeds;
- metrics and intervals;
- gate results;
- compliance reference;
- generated UTC timestamp.

### 15.4 Promotion

Promotion is atomic:

1. write candidate directory;
2. validate every checksum;
3. load artifacts in a clean CPU process;
4. score golden examples;
5. write manifest last;
6. rename to final version;
7. update `artifacts/releases/current.json`.

Never edit a promoted release.

---

## 16. Research notebooks and reports

Notebooks are thin presentations over versioned pipeline outputs.

1. `01_discovery`: query plan, funnel, catalog balance.
2. `02_collection`: quota, errors, metadata distributions, retention.
3. `03_cohorts_and_labels`: duration bands, dispersion, ties, age exclusions, terciles.
4. `04_features`: golden results, OCR runtime/success, feature distributions.
5. `05_baselines`: S0–S4 and lift tables.
6. `06_training`: candidates, hyperparameters, learning curves, seeds.
7. `07_evaluation`: all regimes, permutations, calibration, confounds, transfer.
8. `08_findings_and_story`: only findings supported by release evidence.

Execution:

```bash
make notebooks
```

Every notebook:

- executes from a clean kernel;
- records release version;
- contains no secrets or raw API payloads;
- exports HTML to `artifacts/reports/notebooks/`;
- fails the stage on execution error.

---

## 17. Live channel profile

### 17.1 Window

For a user channel:

- exclude the most recent 60 days;
- scan backward at most 24 months;
- scan at most 500 uploads;
- apply the same `>180s` and other eligibility rules;
- do not require a custom category.

### 17.2 Eligibility tiers

| Eligible videos | Mode |
|---:|---|
| `<25` | insufficient data |
| `25–59` | diagnostic only |
| `>=60` | predictive eligibility check |

### 17.3 Samples

```text
ruler_n = min(30, n)
tail_n = min(30, floor(n/3))
```

- Ruler indices are 30 or fewer evenly spaced rank quantiles including endpoints.
- Top and bottom tails contain unique videos.
- Ruler and tails may overlap.
- No replacement.

### 17.4 Profile artifacts

- ruler video IDs, thumbnails, scores;
- top/bottom tail IDs;
- descriptive lift table;
- dispersion;
- global-model tail AUC and 1,000-resample channel bootstrap interval;
- OOD percentile;
- feature quality;
- model/profile version;
- scanned window.

### 17.5 Channel abstention

Predictive mode abstains when any is true:

- `n < 60`;
- tail AUC `<0.55`;
- tail AUC lower 95% bound `<=0.50`;
- dispersion `<0.50`;
- OOD percentile `>99`;
- canonical/feature failure rate `>10%`;
- model release is not predictive.

Return diagnostic results whenever `n>=25` even if predictive mode abstains.

### 17.6 Lift table

For each explanation feature:

- top median;
- bottom median;
- median difference;
- pooled MAD-standardized difference;
- 95% bootstrap interval;
- sample sizes;
- candidate value when scoring.

Only show an observation when:

- absolute standardized difference `>=0.30`;
- bootstrap interval excludes zero;
- feature quality rate `>=90%`.

Maximum five observations, ordered by absolute effect size.

### 17.7 Ruler percentile

If `k` of `m` ruler scores are below the candidate:

```text
lower = 100 * k / (m + 1)
upper = 100 * (k + 1) / (m + 1)
```

Return integer-rounded interval and the exact phrase:

> Scores above {k} of the {m} sampled thumbnails in this channel ruler.

Do not return a single precise percentile without its interval.

---

## 18. FastAPI service

### 18.1 Startup

At module startup:

- load current release manifest;
- verify checksums;
- load frozen encoders once;
- load scorer/scaler/imputer/calibrators/OOD reference once;
- warm one golden example;
- initialize SQLite job store;
- start one queue worker;
- expose readiness only after warmup.

One Uvicorn process and one worker only.

### 18.2 Queue

- `asyncio.Queue(maxsize=5)`;
- one worker coroutine;
- CPU-heavy functions run through `anyio.to_thread.run_sync` with a `CapacityLimiter(1)`;
- status endpoints stay on the event loop;
- jobs expire after one hour;
- completed profile cache TTL seven days;
- cache maximum 500 profiles or 512 MB, whichever comes first.

### 18.3 HMAC

Required headers:

```text
X-TS-Timestamp
X-TS-Nonce
X-TS-Content-SHA256
X-TS-Client-Hash
X-TS-Signature
```

Canonical signed string:

```text
METHOD
PATH
TIMESTAMP
NONCE
CONTENT_SHA256
CLIENT_HASH
```

Signature: lowercase hex HMAC-SHA256 with `SPACE_SHARED_SECRET`.

Reject:

- timestamp difference over 300 seconds;
- reused nonce within 10 minutes;
- content hash mismatch;
- absent or malformed client hash;
- non-constant-time signature mismatch.

### 18.4 Endpoints

```text
GET  /live
GET  /ready
GET  /v1/version
POST /v1/profiles
GET  /v1/jobs/{job_id}
GET  /v1/profiles/{channel_id}
POST /v1/scores
POST /v1/comparisons
```

All `/v1` endpoints require HMAC.

### 18.5 Profile request

```json
{
  "channel": "https://www.youtube.com/@example",
  "force_refresh": false
}
```

Return HTTP 202:

```json
{
  "job_id": "uuid",
  "state": "queued",
  "queue_position": 1,
  "profile_cache_key": "opaque"
}
```

`Idempotency-Key` is required. Same key and body within 24 hours returns the original job.

### 18.6 Job response

```json
{
  "job_id": "uuid",
  "state": "queued|running|succeeded|failed|expired_on_restart",
  "step": "reading_uploads|filtering|downloading|extracting|scoring|building_profile",
  "completed": 23,
  "total": 90,
  "queue_position": 0,
  "result_url": "/v1/profiles/UC...",
  "error": null
}
```

### 18.7 Score request

Multipart fields:

- `image`: required JPEG/PNG/WebP, maximum 3,000,000 encoded bytes;
- `title`: required, 1–100 Unicode code points;
- `channel_id`: required;
- `profile_version`: required.

Validation:

- magic bytes, not filename;
- maximum decoded 32 million pixels;
- reject animation;
- normalize EXIF;
- OCR timeout 10 seconds;
- entire request timeout 30 seconds after readiness.

### 18.8 Score response

```json
{
  "mode": "predictive",
  "position": {
    "below": 22,
    "ruler_size": 30,
    "percentile_interval": [71, 74],
    "text": "Scores above 22 of the 30 sampled thumbnails in this channel ruler."
  },
  "confidence": "moderate",
  "observations": [],
  "detected": {},
  "abstain": false,
  "model_version": "3.2.0",
  "profile_version": "opaque",
  "window": {
    "from": "date",
    "to": "date",
    "eligible_videos": 118
  },
  "caveat": "Based on view-count patterns, not click-through rate or causal effect."
}
```

Confidence:

- `low`: interval width >5 points or candidate OOD percentile 95–99;
- `moderate`: default;
- `high`: interval width <=4 and OOD percentile <90.

No `beat_probability`.

### 18.9 Compare response

When G9 passes:

```json
{
  "verdict": "a|b|too_close",
  "pairwise_preference_probability": 0.64,
  "threshold": 0.60,
  "model_version": "3.2.0",
  "caveat": "A model preference, not a guarantee of video performance."
}
```

Rules:

- `a` when probability `>=0.60`;
- `b` when probability `<=0.40`;
- otherwise `too_close`.

When G9 fails, always return `too_close` and omit probability.

### 18.10 Errors

Every error:

```json
{
  "error": {
    "code": "stable_snake_case",
    "message": "plain-language public message",
    "request_id": "uuid",
    "retryable": false
  }
}
```

Required codes:

```text
invalid_channel
channel_not_found
insufficient_data
diagnostic_only
profile_not_ready
profile_version_mismatch
queue_full
quota_reserve
invalid_image
image_too_large
unsupported_image
feature_extraction_failed
prediction_abstained
comparison_unavailable
unauthorized
replay_detected
service_not_ready
job_expired
internal_error
```

---

## 19. Next.js application

### 19.1 Routes

| Route | Required behavior |
|---|---|
| `/` | Product premise, channel input, limitations adjacent to CTA |
| `/channel/[id]` | Profile progress, diagnostic, ruler, lift table, abstention |
| `/score` | Candidate upload and ruler position when enabled |
| `/compare` | Two candidates, winner or `too_close` |
| `/method` | Complete methodology generated from release evidence |
| `/story` | Findings narrative generated from checksum-sealed findings |
| `/privacy` | Data use, retention, deletion contact, platform attribution |

### 19.2 Proxy

Browser calls only same-origin Next.js route handlers. Route handlers:

- validate public input;
- normalize the first Vercel-provided forwarded IP with a real IP-address parser;
  IPv6 addresses are reduced to their `/64` network before hashing;
- derive `X-TS-Client-Hash` as HMAC-SHA256 of the normalized client IP using
  `SPACE_SHARED_SECRET`, without forwarding the raw IP;
- create HMAC headers server-side;
- forward to Space;
- never expose Space secret;
- allow the Space to enforce the authoritative per-client rate limit;
- cap uploads before forwarding;
- pass request IDs.

The Space URL may appear in server configuration but is not treated as a security boundary.

### 19.3 State matrix

Every applicable page implements:

- idle;
- validating;
- Space waking;
- queued;
- running with named step;
- success predictive;
- success diagnostic-only;
- success abstained;
- insufficient data;
- unsupported/OOD;
- quota reserve;
- queue full;
- expired/restart required;
- network error;
- service failure.

No bare indefinite spinner.

### 19.4 Ruler

Horizontal strip of sampled thumbnails ordered by score:

- candidate is taller with yellow fill and 2px ink outline;
- exact below/ruler counts shown;
- percentile interval shown;
- keyboard-scrollable;
- thumbnails have accessible labels and YouTube links;
- reduced-motion view is static.

### 19.5 Design tokens

```css
--ink: #12101C;
--paper: #FFFFFF;
--mist: #F7F5FF;
--volt: #6B2BFF;
--bolt: #FFE81A;
--flare: #FF2E88;
--mute: #6E6A85;
--line: #E4E0F5;
```

Semantic pairing:

- strong: `--volt` + solid;
- weak: `--flare` + diagonal hatch;
- user upload: `--bolt` + 2px ink outline;
- neutral: `--mute` + dotted border.

No gradients.

### 19.6 Typography

- Display: Space Grotesk 700
- Body: Inter 400/500
- Data: JetBrains Mono 400
- Scale: 64/40/28/20/16/14

Fonts are self-hosted or loaded through an approved Next.js mechanism with fallbacks.

### 19.7 Accessibility

- WCAG 2.2 AA target;
- 375px minimum layout;
- visible keyboard focus;
- color never the only encoding;
- `prefers-reduced-motion`;
- semantic headings/landmarks;
- form errors associated with fields;
- chart data available as a table;
- axe critical/serious violations zero;
- Playwright keyboard-only path passes.

### 19.8 Voice

Use direct, competent, non-causal copy.

Required caveat:

> Based on view-count patterns, not click-through rate or causal effect. Views are affected by the video itself, timing, guests, and recommendation exposure.

Forbidden:

- “add a face to improve performance”;
- “this thumbnail will win”;
- “predicted views”;
- “CTR score”;
- “AI knows what works.”

Preferred:

> Your stronger videos usually have less detected text area. This candidate has more than that observed range.

### 19.9 Method page

Generated from `artifacts/releases/<version>/evaluation.json` and includes:

1. question and supported population;
2. inability to measure public CTR;
3. autonomous discovery and its selection bias;
4. categories and transfer sets;
5. long-form/duration/cohort rules;
6. terciles and ties;
7. age and source audits;
8. baseline/model ladder;
9. held-out-channel result and interval;
10. category, band, language, transfer results;
11. calibration;
12. separation sensitivity;
13. permutation evidence;
14. abstention;
15. limitations and policy/data retention.

### 19.10 Story page

Generated only from findings in `story_findings.json`. A finding qualifies when:

- release gate relevant to it passed;
- effect interval excludes zero;
- effect size exceeds display threshold;
- at least 50 channels contribute;
- wording passes non-causal copy tests.

No predetermined result is allowed.

---

## 20. Security, privacy, and abuse controls

### 20.1 Input and SSRF

- parse only YouTube channel IDs, handles, and allowlisted YouTube URLs;
- never fetch an arbitrary user URL;
- thumbnail hosts allowlisted;
- redirects limited to three and revalidated;
- private/local IP ranges rejected;
- DNS rebinding protections applied.

### 20.2 Rate limits

The Space enforces SQLite token buckets keyed by the authenticated
`X-TS-Client-Hash`:

- profile starts: 3/client/hour;
- scores: 30/client/hour;
- comparisons: 20/client/hour;
- global profile queue 5;
- same channel refresh once per hour unless authorized `force_refresh`;
- daily quota safety reserve;
- nonce replay cache.

The Next.js route handler may reject obvious bursts earlier, but only the Space
limit is authoritative because serverless in-memory counters are not durable.

### 20.3 Logging

Structured JSON logs include:

- timestamp;
- level;
- service;
- request/run/job ID;
- event;
- duration;
- status/error code;
- model version.

Never log:

- API keys/tokens/HMAC secret;
- image bytes;
- full title/description;
- raw request body;
- unredacted query strings containing user content.

Hash channel IDs in aggregate operational metrics; response payload may contain the public channel ID.

### 20.4 Privacy

- candidate uploads processed in memory and discarded;
- no user account/history;
- cached profiles contain public derived data and obey approved retention;
- privacy page exposes deletion contact;
- retention job runs daily in CI/scheduled environment.

### 20.5 Dependency security

CI runs:

- `uv run pip-audit`;
- `pnpm audit --prod`;
- Trivy container scan;
- Gitleaks secret scan;
- Syft SBOM generation.

The first bootstrap resolves and records immutable container digests for Trivy,
Gitleaks, and Syft in `config/tool-lock.json`; later runs use only those digests.

An unaccepted critical vulnerability blocks deployment.

---

## 21. Deployment

### 21.1 API image

Docker multi-stage build:

- pinned Python base digest;
- non-root user;
- locked dependencies;
- encoder and OCR models baked into image;
- release artifacts copied read-only;
- no development tools in runtime stage;
- healthcheck on `/live`;
- port 7860.

### 21.2 Hugging Face deployment

`infra/scripts/deploy_hf.py`:

1. creates or resolves `HF_SPACE_ID`;
2. configures Docker SDK;
3. writes secrets via Hugging Face API;
4. pushes exact API source/release commit;
5. waits for running status;
6. polls `/ready`;
7. records build/runtime metadata and the returned Space runtime URL.

Public Space requests still require HMAC.

### 21.3 Vercel deployment

`infra/scripts/deploy_vercel.ts`:

1. links the configured project;
2. writes server-only `SPACE_BASE_URL`, `SPACE_SHARED_SECRET`, and other
   environment variables;
3. writes `NEXT_PUBLIC_*` variables only for public values;
4. builds locally first;
5. deploys production;
6. records deployment ID and URL;
7. runs smoke tests.

### 21.4 Cold start

Measure:

- Space build time;
- cold `/ready` time;
- warm score p50/p95;
- profile p50/p95 for 60 and 300 eligible videos;
- peak RSS.

UI supports at least 120 seconds of Space warmup. No fixed 30–60 second promise.

### 21.5 Performance budgets

On HF CPU Basic:

- warm `/ready`: <1 second;
- candidate score p95: <=15 seconds;
- compare p95: <=25 seconds;
- 90-image profile p95: <=180 seconds after metadata retrieval;
- peak RSS: <14 GB;
- status endpoint p95 during profile: <=500 ms.

Web:

- Lighthouse accessibility >=95;
- initial JavaScript <=250 KB gzip per route excluding chart lazy chunks;
- LCP <=2.5 seconds on methodology-free landing-page test profile;
- CLS <=0.1.

Failure to meet a budget blocks predictive production enablement but may allow a clearly labeled local/demo diagnostic release.

---

## 22. Tests

### 22.1 Unit

- schemas;
- duration bands;
- eligibility;
- ties;
- terciles;
- weights;
- quota arithmetic;
- feature formulas;
- HMAC;
- error mapping;
- percentile interval;
- sampling.

### 22.2 Property tests

- no channel leakage for arbitrary generated groups;
- label class symmetry within valid cohorts;
- sample indices unique/in range;
- canonicalization always returns 640×360 or explicit rejection;
- idempotency key consistency;
- HMAC mutations fail.

### 22.3 Golden

- image canonicalization;
- handcrafted features;
- OCR;
- embeddings;
- release loading/scores;
- notebook/profile parity.

### 22.4 Integration

- recorded API fixtures, never live YouTube in PR CI;
- collection pagination/retry/quota;
- raw-to-Parquet pipeline;
- feature cache invalidation;
- one miniature training fold;
- API queue/status;
- Next.js proxy/HMAC.

### 22.5 Release

- full five-fold evaluation;
- permutations;
- bootstraps;
- confounds;
- transfer;
- calibration;
- security/load;
- artifact promotion.

### 22.6 End-to-end

Playwright covers:

1. valid channel predictive flow;
2. diagnostic-only channel;
3. insufficient channel;
4. abstention;
5. cold-start progress;
6. queue full;
7. expired job;
8. score upload;
9. compare `too_close`;
10. keyboard/reduced-motion;
11. methodology release values;
12. privacy/deletion link.

---

## 23. CI and scheduled automation

### 23.1 Pull request CI

```bash
make lint
make typecheck
make test-unit
make test-integration-fixtures
make test-web
make security-scan
```

No external credentials required.

### 23.2 Release validation

Credentialed workflow-dispatch trigger:

```bash
make release-validate
```

Runs the research pipeline through artifact promotion but not deployment unless `DEPLOY=true`.

### 23.3 Scheduled

- daily: raw-data retention and cache cleanup;
- weekly: dependency/security report, no auto-upgrade;
- monthly: live API fixture refresh under quota;
- model retraining: never automatic on a calendar alone; run only when explicitly starting a new versioned autonomous run.

The deployed model remains frozen until a new release passes all gates.

---

## 24. Make targets

Required:

```text
make doctor
make bootstrap
make autonomous
make resume
make lint
make format
make typecheck
make test
make test-unit
make test-integration-fixtures
make test-release
make test-web
make notebooks
make discover
make collect
make features
make train
make evaluate
make release-validate
make build-api
make build-web
make local-e2e
make deploy-api
make deploy-web
make production-smoke
make rotate-service-secret
make retention
make final-report
```

`make autonomous` must be safe to rerun. `make resume` is an alias for the same orchestrator with `--resume`.

---

## 25. Gemini execution guide

This section is addressed directly to Gemini or another autonomous coding agent.

### 25.1 First action

Before editing:

1. Read `spec.md` completely.
2. Read root `GEMINI.md` completely.
3. Read `docs/implementation-status.yaml`.
4. Run `make doctor`.
5. Compare the current repository against the required structure.
6. Update the implementation plan, but do not change this specification.

### 25.2 Durable context

Create and maintain:

```yaml
# docs/implementation-status.yaml
spec_version: "3.2"
current_phase: scaffold
requirements:
  AUT-001: {status: pending, evidence: []}
blockers: []
last_verified_commit: null
next_command: "make doctor"
```

Update it after each verified phase, not after every file edit.

Do not rely on conversational memory. The repository is the memory.

### 25.3 Work style

- Implement one DAG phase at a time.
- Write tests with or before the implementation.
- Prefer small modules with explicit schemas.
- Run the narrowest relevant test after each change.
- Run `make lint typecheck test-unit` at phase boundaries.
- Never hand-edit generated metrics or artifacts.
- Never declare success from code inspection alone.
- Record the exact command and output evidence for each requirement.
- Commit only after a phase passes if the environment permits commits.

### 25.4 Gemini/Antigravity configuration

Place durable project instructions in `GEMINI.md`. Enable:

- sandboxing for shell/file operations;
- checkpointing/session recovery;
- project-only write access;
- explicit expansion for network/deployment commands;
- notifications for action-required states.

The Gemini CLI documentation supports sandboxing, project instruction memory, non-interactive use, and checkpoints. If the user's individual Gemini CLI tier is unavailable, use the current supported Antigravity/Gemini agent surface; do not redesign the repository around the runner.

Official references:

- https://github.com/google-gemini/gemini-cli/blob/main/docs/cli/sandbox.md
- https://github.com/google-gemini/gemini-cli/blob/main/docs/reference/configuration.md
- https://github.com/google-gemini/gemini-cli/blob/main/docs/cli/cli-reference.md

### 25.5 Suggested root `GEMINI.md`

```markdown
# Thumbnail Signal agent instructions

Read `spec.md` completely before acting. It is normative.

Work through `docs/implementation-status.yaml` and the spec's DAG in order.
Do not change thresholds, categories, model families, schemas, or product claims.
Do not skip failed gates. Predictive-gate failure branches to diagnostic-only.
Never expose or print secrets.
Never edit generated evidence to make a test pass.
Use source modules for logic; notebooks are presentations only.
After each phase, run its tests and attach paths to evidence in the status file.

If blocked by credentials, legal approval, external account ownership, or a true
spec contradiction, write `docs/open-questions/<timestamp>-<slug>.md` using the
schema in §31 and stop only the affected branch. Otherwise make the documented
default decision and continue.

The repository, manifests, and status file are durable memory. Re-read them when
resuming. Finish with `make autonomous` and do not claim completion until
`artifacts/reports/final-run-report.md` exists and production smoke tests pass.
```

### 25.6 Prompt for the initial Gemini run

```text
Build Thumbnail Signal exactly to spec.md v3.2.

Start by reading spec.md, GEMINI.md, and docs/implementation-status.yaml in full.
Run make doctor, inventory the repository, and implement the first incomplete DAG
phase. Continue phase by phase. Preserve state and evidence in the repository so
you can resume across sessions. Do not change gates or product claims. When the
codebase is complete, run make autonomous through production-smoke.

Pause and ask me only for missing credentials, legal/policy approval, external
account actions, or a genuine contradiction that the spec does not resolve.
Otherwise use the exact defaults in the spec and continue.
```

### 25.7 Prompt for resuming

```text
Resume Thumbnail Signal v3.2.

Re-read spec.md, GEMINI.md, docs/implementation-status.yaml, and the latest
StageEvidence. Verify the last succeeded stage and its hashes. Run the recorded
next_command. Continue only from the first incomplete or invalidated stage.
Do not repeat valid work and do not alter thresholds.
```

### 25.8 Tips specific to Gemini

1. Keep the implementation plan in a file; long autonomous builds will outlive one context window.
2. Use structured schemas for status/evidence rather than prose-only notes.
3. Ask tools to verify outputs; do not infer that a command succeeded.
4. When several files implement one contract, search for all consumers before editing.
5. Prefer repository-local primary documentation and pinned locks over remembered package APIs.
6. Use the sandbox for data/model tooling; request narrow network permission only for official endpoints.
7. Checkpoint before dependency upgrades, migrations, release promotion, or deployment.
8. Never use Gemini itself to generate research labels, category assignments, metrics, or findings. Those are deterministic code outputs.
9. Do not “improve” weak experimental results. Follow the diagnostic-only branch.
10. On deployment failures, preserve the successful local release and retry only the deployment stage.
11. Keep secrets out of prompts. Refer to environment variable names, never values.
12. Re-open the spec section relevant to the current phase instead of relying on a summary.

---

## 26. Requirement-to-test traceability

Minimum requirement IDs:

| ID | Requirement | Required evidence |
|---|---|---|
| AUT-001 | One-command resumable DAG | orchestrator integration test |
| AUT-002 | Stage hashing/idempotency | rerun test |
| AUT-003 | Predictive failure branches diagnostic-only | branch E2E |
| CMP-001 | G0 cannot self-approve | compliance unit test |
| DSC-001 | Fixed 10-category discovery | discovery fixture |
| DSC-002 | Category thresholds and balancing | catalog report/test |
| DAT-001 | Quota and retention | ledger/retention tests |
| DAT-002 | Canonical VideoRecord | schema tests |
| LAB-001 | Duration cohorts and terciles | unit/property tests |
| LAB-002 | Age rejection | fixture test |
| IMG-001 | Canonicalization | golden hashes |
| FTR-001 | Exact feature formulas | golden values |
| FTR-002 | Train-only preprocessing | row-ID audit |
| SPL-001 | Zero group leakage | split property test |
| MOD-001 | Baseline ladder | evaluation artifact |
| MOD-002 | Neural budget/frozen encoders | architecture test |
| GAT-001 | Permutation gate | gate evidence |
| GAT-002 | Utility gate | gate evidence |
| GAT-003 | Calibration/pairwise branches | gate evidence |
| REL-001 | Immutable release | checksum/promotion test |
| PRF-001 | Live sampling and abstention | profile tests |
| API-001 | HMAC/replay | security tests |
| API-002 | Responsive bounded queue | load test |
| API-003 | Upload constraints | security tests |
| WEB-001 | Complete state matrix | component/E2E tests |
| WEB-002 | Accessibility | axe/Playwright |
| DEP-001 | HF deploy/readiness | deployment evidence |
| DEP-002 | Vercel deploy/smoke | deployment evidence |
| GEM-001 | Durable Gemini instructions/status | file/schema test |

`docs/implementation-status.yaml` must include every ID. Completion requires a non-empty evidence path for every applicable ID.

---

## 27. Final report

`artifacts/reports/final-run-report.md` contains:

- run/release IDs and commits;
- bootstrap/compliance state;
- discovery and catalog funnel;
- collection/retention/quota summary;
- cohort/filter/label counts;
- feature/OCR runtimes and quality;
- all model candidates;
- all evaluation regimes and intervals;
- every gate result;
- selected release mode and rationale;
- API/web/local E2E results;
- deployment URLs/IDs without secrets;
- production smoke results;
- warnings and unresolved external limitations;
- exact reproduction command.

Also write machine-readable `final-run-report.json`.

---

## 28. Definition of done

The project is complete only when:

1. `make autonomous` exits zero for either a valid predictive release or a valid
   diagnostic-only release. It exits nonzero for blocked, integrity-failed,
   leakage-failed, security-failed, or deployment-failed runs.
2. All applicable traceability IDs have evidence.
3. A promoted immutable release exists.
4. Every notebook executes.
5. PR and release test suites pass.
6. API and web production deployments are healthy.
7. Production smoke tests pass.
8. Privacy/methodology pages match the release.
9. The final report exists.
10. No secret scan finding remains.
11. Raw-data retention is scheduled.
12. The public app clearly indicates predictive, diagnostic-only, or abstaining mode.

---

## 29. Expected autonomous outcomes

### 29.1 Successful predictive result

Deploy full diagnostic, score, and validated compare features.

### 29.2 Weak but valid model

When G6 fails:

- deploy diagnostic channel analysis;
- disable score;
- disable compare;
- methodology leads with the null/weak result;
- story uses only valid descriptive findings.

This is a successful project outcome.

### 29.3 Pairwise-only failure

Keep candidate scoring; compare always returns `too_close`.

### 29.4 Compliance/data/leakage failure

Do not deploy. Produce the failure report and ask the user under §31.

---

## 30. Prohibited autonomous shortcuts

- DOM scraping YouTube pages when the API provides the data.
- Using `yt-dlp` or downloading video/audio.
- Treating duration `<=60s` as the Shorts rule.
- Random row train/test split.
- Fitting scaler, bins, PCA, covariance, calibrator, or thresholds on held-out rows.
- Feeding category, subscriber count, channel ID, age, duration, thumbnail tier, or raw views into the primary model.
- Using an LLM to label videos or create findings.
- Keeping middle-tercile rows for the primary loss.
- Fine-tuning frozen encoders.
- Increasing model size after weak results.
- Changing a gate after seeing held-out metrics.
- Calling single-item calibration “beat probability.”
- Returning a pairwise winner below threshold.
- Running CPU profile work directly on the event loop.
- Treating a hidden Space URL as authentication.
- Logging candidate images/titles or secrets.
- Deploying commercial use on Vercel Hobby.
- Claiming completion without production smoke evidence.

---

## 31. Open-question and escalation protocol

This specification intentionally resolves implementation choices. The agent asks the user only when:

- a required credential/account action is missing;
- compliance approval is absent, expired, or ambiguous;
- an external provider changed incompatibly;
- three discovery cycles cannot reach a category hard minimum;
- a real contradiction exists between two normative requirements;
- continuing would require changing a gate, product scope, data right, or paid plan.

Write:

```text
docs/open-questions/<UTC timestamp>-<slug>.md
```

Schema:

```markdown
# Open question: <title>

## Blocking stage
<stage and run ID>

## Evidence
<commands, errors, artifact paths, and relevant spec sections>

## Why the spec does not resolve it
<precise conflict>

## Options
1. <option and consequences>
2. <option and consequences>

## Recommendation
<one recommended option and rationale>

## Work safely completed
<what remains valid>

## Exact user decision needed
<one concise question>
```

Set the affected stage to `blocked_human`. Continue unrelated safe work only when the DAG permits it.

---

## 32. Normative default configuration

The repository must materialize the scattered contracts above into the following
configuration values. Values in this section are defaults and normative, not
examples.

### 32.1 `config/project.yaml`

```yaml
spec_version: "3.2"
project_name: thumbnail-signal
timezone: UTC
primary_seed: 1729
deployment_enabled: true
release_version: "3.2.0"
paths:
  raw: data/raw
  staged: data/staged
  processed: data/processed
  features: data/features
  reports: artifacts/reports
  releases: artifacts/releases
orchestrator:
  max_stage_attempts: 3
  network_backoff_seconds: [2, 8, 32]
  atomic_promotions: true
  resume: true
```

### 32.2 `config/discovery.yaml`

In addition to the exact queries in §7.3:

```yaml
region_code: PH
safe_search: moderate
results_per_call: 50
page_count: 1
search_calls_per_cycle: 66
daily_search_reserve: 10
maximum_cycles: 3
core_target_per_category: 75
core_minimum_per_category: 50
transfer_target_per_category: 50
transfer_minimum_per_category: 35
category_min_score: 0.65
category_min_margin: 0.15
subscriber_bands:
  micro: [0, 9999]
  small: [10000, 99999]
  mid: [100000, 999999]
  large: [1000000, null]
unknown_subscriber_max_fraction: 0.20
latest_videos_for_classification: 50
minimum_recent_uploads_24m: 5
```

### 32.3 `config/cohorts.yaml`

```yaml
minimum_duration_seconds: 181
duration_bands:
  short_longform: [181, 600]
  standard: [601, 1800]
  long: [1801, null]
minimum_closed_age_days: 365
maximum_closed_years_per_channel: 2
minimum_rows_before_labeling: 24
minimum_rows_per_class_after_ties: 8
maximum_rows_per_class: 50
minimum_view_count: 100
minimum_log_view_iqr: 0.50
age_audit:
  auc_trigger: 0.55
  bootstrap_repetitions: 1000
  confidence: 0.95
```

### 32.4 `config/model.yaml`

```yaml
image_encoder: openai/clip-vit-base-patch32
text_encoder: intfloat/multilingual-e5-small
text_prefix: "query: "
freeze_encoders: true
embedding_projection_dim: 128
hand_projection_dim: 64
head_hidden_dims: [256, 64]
embedding_dropout: 0.10
head_dropout_candidates: [0.15, 0.25]
optimizer: AdamW
learning_rate_candidates: [0.0001, 0.0003]
weight_decay_candidates: [0.0001, 0.001]
batch_size: 256
max_epochs: 100
early_stopping_patience: 10
gradient_clip_norm: 1.0
training_seeds: [17, 29, 43]
outer_folds: 5
inner_folds: 3
outer_seed: 1729
inner_seed: 1730
pairwise_max_pairs_per_cohort: 20
```

### 32.5 `config/gates.yaml`

```yaml
collection_max_error_rate: 0.05
decode_max_error_rate: 0.02
source_tier_auc_trigger: 0.55
embedding_cpu_mps_min_cosine: 0.999
score_cpu_mps_max_abs_diff: 0.0001
profile_parity_max_abs_diff: 0.00001
permutation_repetitions: 100
permutation_required_percentile: 0.99
permutation_mean_range: [0.48, 0.52]
predictive_auc_minimum: 0.58
predictive_auc_lower_bound_minimum: 0.50
high_auc_audit_trigger: 0.85
single_ece_maximum: 0.10
pairwise_auc_minimum: 0.58
pairwise_auc_lower_bound_minimum: 0.50
pairwise_ece_maximum: 0.10
pairwise_position_mean_range: [0.49, 0.51]
ood_max_percentile: 99
separation_strict_monotonic_required: false
security_critical_vulnerabilities_allowed: 0
```

### 32.6 `config/profile.yaml`

```yaml
exclude_recent_days: 60
maximum_window_days: 730
maximum_scanned_uploads: 500
insufficient_below: 25
predictive_minimum: 60
ruler_maximum: 30
tail_maximum: 30
tail_alignment_auc_minimum: 0.55
tail_bootstrap_repetitions: 1000
dispersion_minimum: 0.50
feature_failure_max_fraction: 0.10
observation_min_abs_effect: 0.30
observation_maximum: 5
compare_upper_threshold: 0.60
compare_lower_threshold: 0.40
```

### 32.7 `config/service.yaml`

```yaml
queue_maximum: 5
worker_count: 1
uvicorn_workers: 1
job_ttl_seconds: 3600
profile_cache_ttl_seconds: 604800
profile_cache_max_items: 500
profile_cache_max_bytes: 536870912
hmac_max_clock_skew_seconds: 300
nonce_ttl_seconds: 600
upload_max_encoded_bytes: 3000000
upload_max_decoded_pixels: 32000000
ocr_timeout_seconds: 10
score_timeout_seconds: 30
rate_limits:
  profile_per_client_hour: 3
  score_per_client_hour: 30
  compare_per_client_hour: 20
```

Tests must compare these files with the contracts in this specification through
schema validation and semantic assertions. A config value outside the permitted
contract fails bootstrap; it is not silently coerced.

---

## 33. Current primary references

- YouTube search quota: https://developers.google.com/youtube/v3/docs/search/list
- YouTube quota transition/history: https://developers.google.com/youtube/v3/revision_history
- YouTube derived metrics: https://developers.google.com/youtube/terms/derived-metrics-policy
- YouTube developer policies: https://developers.google.com/youtube/terms/developer-policies
- YouTube quota/compliance audits: https://developers.google.com/youtube/v3/guides/quota_and_compliance_audits
- YouTube three-minute Shorts: https://support.google.com/youtube/answer/15424877?hl=en
- Hugging Face Spaces hardware/lifecycle/visibility: https://huggingface.co/docs/hub/main/spaces-overview
- Vercel function limits: https://vercel.com/docs/functions/limitations
- Vercel Hobby plan: https://vercel.com/docs/plans/hobby
- FastAPI background-task guidance: https://fastapi.tiangolo.com/tutorial/background-tasks/
- RapidOCR: https://rapidai.github.io/RapidOCRDocs/main/install_usage/rapidocr/install/
- CLIP model: https://huggingface.co/openai/clip-vit-base-patch32
- Gemini CLI sandbox: https://github.com/google-gemini/gemini-cli/blob/main/docs/cli/sandbox.md
- Gemini CLI configuration/checkpointing: https://github.com/google-gemini/gemini-cli/blob/main/docs/reference/configuration.md
