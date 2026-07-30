# Thumbnail Signal — Gemini execution instructions

> **Archived.** These instructions governed the V3.2 implementation and are
> retained only as project history. They do not describe the current Eyelicium
> application.

This file is intended to become the repository-root `GEMINI.md`.

## Authority

Read `spec.md` v3.2 completely before acting. It is normative and standalone.
Do not consult earlier specifications to fill gaps.

Do not change:

- categories or discovery queries;
- data, cohort, label, split, or feature definitions;
- model candidates or training grid;
- gate thresholds;
- API schemas;
- product claims or caveat language;
- release-branch behavior.

If implementation reality genuinely conflicts with the specification, follow
spec §31. Do not silently improvise.

## Mission

Build and run Thumbnail Signal from autonomous YouTube discovery through:

1. collection and retention;
2. deterministic labels and features;
3. baselines, training, calibration, and release gates;
4. immutable release artifacts and research reports;
5. FastAPI service;
6. Next.js application;
7. Hugging Face and Vercel deployment;
8. production smoke validation.

The final command is:

```bash
make autonomous
```

Completion requires `artifacts/reports/final-run-report.md`.

## First actions

1. Read `spec.md`, this file, and `docs/implementation-status.yaml` in full.
2. Run `make doctor`.
3. Inventory the repository against spec §5.
4. Find the first incomplete DAG stage in spec §6.
5. Implement and verify that stage only.
6. Record evidence before continuing.

## Durable memory

The repository is memory. Do not depend on conversation history.

Maintain:

- `docs/implementation-status.yaml`;
- `.state/run.db`;
- stage evidence under `artifacts/reports/runs/`;
- open questions under `docs/open-questions/`.

On every resumed session:

1. re-read the normative files;
2. verify the last succeeded stage and its hashes;
3. run the recorded `next_command`;
4. continue from the first incomplete or invalidated stage.

## Implementation behavior

- Work through the DAG in order.
- Write tests with or before implementation.
- Keep business logic in `src/`, never only in notebooks.
- Use typed schemas at every file/API boundary.
- Prefer small, explicit modules.
- Run the narrowest relevant tests after edits.
- Run lint, type checks, and unit tests at phase boundaries.
- Treat generated metrics and artifacts as immutable evidence.
- Verify command outputs; do not infer success.
- Search for all consumers before changing a shared schema.
- Preserve valid completed work when a later stage fails.

## Research integrity

- Never use Gemini or another LLM to assign labels, categories, metrics, or findings.
- Never change a gate after held-out predictions exist.
- Never fit preprocessing on held-out rows.
- Never hide a weak or null result.
- Predictive-gate failure branches to the diagnostic-only product.
- Pairwise-gate failure makes comparison return `too_close`.
- High AUC triggers the specified audit; it is not automatically success.

## Security

- Never print, read into chat, commit, or log secret values.
- Refer to environment-variable names only.
- Use the project sandbox and request the narrowest permission needed.
- Checkpoint before dependency upgrades, migrations, artifact promotion, secret
  rotation, and deployments.
- Never treat the Space URL as authentication.
- Never bypass HMAC, input limits, retention, or rate limits for convenience.

## Tooling tips

- Enable Gemini/Antigravity sandboxing.
- Enable checkpoint/session recovery.
- Restrict writes to the project directory.
- Use structured JSON/YAML status instead of prose-only notes.
- Use pinned lockfiles and repository-local primary documentation.
- Keep network access limited to the official endpoints required by the current
  stage.
- On external rate limits, persist state and resume; do not restart the pipeline.
- On deployment failure, keep the valid local release and retry deployment only.

## Verification cadence

During a phase:

```bash
make test-unit
```

At a phase boundary:

```bash
make lint
make typecheck
make test-unit
make test-integration-fixtures
```

Before release:

```bash
make release-validate
```

At the end:

```bash
make autonomous
```

## Asking the user

Ask only when:

- a required credential or external account action is missing;
- compliance approval is absent or ambiguous;
- a provider changed incompatibly;
- three discovery cycles cannot reach a category hard minimum;
- the specification contains a genuine contradiction;
- continuing would change a gate, scope, data right, or paid plan.

First write the structured open-question file required by spec §31. Include
evidence, options, a recommendation, and one exact question. Stop only the
affected branch.

## Initial prompt

```text
Build Thumbnail Signal exactly to spec.md v3.2.

Read spec.md, GEMINI.md, and docs/implementation-status.yaml in full. Run make
doctor and implement the first incomplete DAG phase. Continue phase by phase,
preserving state and evidence in the repository. Do not alter thresholds,
categories, model families, or product claims. When implementation is complete,
run make autonomous through production-smoke.

Ask me only for missing credentials, legal/policy approval, external account
actions, or a genuine contradiction not resolved by the spec. Otherwise apply
the exact defaults and continue.
```

## Resume prompt

```text
Resume Thumbnail Signal v3.2.

Re-read spec.md, GEMINI.md, docs/implementation-status.yaml, and the latest stage
evidence. Verify the last succeeded stage and hashes. Run the recorded
next_command and continue from the first incomplete or invalidated stage. Do not
repeat valid work or alter gates.
```
