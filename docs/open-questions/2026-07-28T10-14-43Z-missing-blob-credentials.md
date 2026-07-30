# Open question: Missing Vercel Blob Credentials

## Blocking stage
first-look-study-export

## Evidence
- Ran `vercel env pull .env.local`
- Resulted in: `> No Environment Variables found for jpaulfernandezs-projects/attention-study`
- `pnpm study:export` failed with: `Error: Blob credentials are required. Run vercel link and vercel env pull .env.local, or configure the legacy BLOB_READ_WRITE_TOKEN fallback.`

## Why the spec does not resolve it
The runbook states to confirm the Vercel project is connected to the private Blob store through OIDC and to pull the environment variables. However, the Vercel environment does not contain the required `BLOB_STORE_ID` or `BLOB_READ_WRITE_TOKEN`, which means the Blob store has not been created or linked to the project in the Vercel dashboard. I cannot interactively provision external resources in Vercel.

## Options
1. Manually create the Blob store in the Vercel dashboard, link it to the `attention-study` project, and notify me to retry.
2. Provide a legacy `BLOB_READ_WRITE_TOKEN` directly.

## Recommendation
Option 1: Link the Blob store natively in Vercel to allow OIDC token authentication, which is the preferred and more secure method described in the runbook.

## Work safely completed
Vercel CLI is authenticated, and the project is successfully linked locally.

## Exact user decision needed
Could you please create and link the Vercel Blob store to the `attention-study` project in your Vercel dashboard (or provide the `BLOB_READ_WRITE_TOKEN`), so I can complete the export?
