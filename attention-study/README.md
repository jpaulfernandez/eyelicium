# Eyelicium Choice Study

The Eyelicium choice study is a standalone Next.js application for measuring
first-choice thumbnail salience. The active `first-look-general-v1` study contains 500
blinded thumbnails from 10 broad YouTube content categories and 307 source
channels.

Every category contributes 50 thumbnails. Each mobile round contains one
thumbnail from every category; desktop contains two from every category.
Titles, channel identities, view counts, and model labels are not shown.
This is an attention proxy, not eye tracking or a universal quality score.

The full recruitment, export, validation, and post-study ML handoff is in
[`STUDY_RUNBOOK.md`](./STUDY_RUNBOOK.md).

## Protocols

| Protocol | Presentation | Balanced sample |
| --- | --- | --- |
| `desktop20` | 20 thumbnails in a 5 by 4 grid | 50 completions |
| `mobile10` | 10 thumbnails in a 2 by 5 portrait grid | 100 completions |

Desktop recruitment uses five pack URLs, with 10 completed participants per
URL:

```text
/?pack=p01
/?pack=p02
/?pack=p03
/?pack=p04
/?pack=p05
```

Mobile recruitment uses both `variant=a` and `variant=b` for every pack, with
10 completed participants per pack and variant combination:

```text
/?pack=p01&variant=a
/?pack=p01&variant=b
```

Repeat that pair through `p05`. Exact cohort balance gives every thumbnail 20
judgments within each protocol. Desktop and mobile results must be analyzed
separately because their choice-set sizes differ.

Append `?reset` to `/`, or `&reset` to a recruitment URL, to discard the
current browser session and start a new anonymous session:

```text
/?reset
/?pack=p02&variant=a&reset
```

## Data storage

The browser writes each event to `localStorage`, then immediately posts it to
`/api/events`. A private Vercel Blob store connected with Vercel OIDC persists:

- session start;
- every completed trial, including partial sessions;
- session completion after all 10 rounds.

Stable event paths make retries idempotent. Failed events retry when the
participant resumes or connectivity returns. The exporter identifies complete
and incomplete sessions so primary analysis can retain only completed sessions.

OIDC is preferred. Connect the project to a private Blob store in Vercel's
Storage dashboard. Vercel injects `BLOB_STORE_ID` and supplies a short-lived
request token automatically. No permanent credential needs to be committed or
copied into the deployment.

For local Blob access and exports, link the checkout and pull its environment:

```bash
vercel link
vercel env pull .env.local
```

`BLOB_READ_WRITE_TOKEN` remains an optional legacy/local fallback. Never commit
it. If a token is exposed, rotate it before deployment.

## Development

```bash
pnpm install
pnpm dev
```

The application runs at `http://localhost:3001`.

Verify the app with:

```bash
pnpm build
pnpm test
```

## Vercel deployment

Import this repository as a Next.js project. Connect a Vercel Blob store with
Private access, then use the store's Projects tab to connect
`thumbnail-attention-study` with OIDC. Redeploy after changing the connection.
Complete one test session and confirm private objects appear under
`first-look-study/` before recruitment.

## Export

Link the project, pull its environment, and run:

```bash
vercel link
vercel env pull .env.local
pnpm study:export
```

The exporter uses the same OIDC connection and writes `events.ndjson`,
`trials.csv`, and `summary.json` under a timestamped output directory. A legacy
`BLOB_READ_WRITE_TOKEN` is used only when `BLOB_STORE_ID` is unavailable.
`trials.csv` includes the selected category and the category order for each
choice set. The public manifest contains only opaque stimulus IDs, broad
categories, and local asset paths. The private video and channel source map is
intentionally excluded from this repository.
