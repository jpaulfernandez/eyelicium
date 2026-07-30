# V4 Blocked and Deferred Work

> **Archived.** The work recorded here was resolved or superseded before the
> current Eyelicium application.

Recorded: 2026-07-26
Superseded: 2026-07-27 — every reference build listed here has been completed
and the ablation study has run. See "Resolution" below.

## Current release state

V4 is `EVALUATED`. All four measurement references are built, the two-regime
ablation study has run, and its result is sealed in
[`artifacts/v4/release.json`](../../../artifacts/v4/release.json).

Both evaluation regimes **failed** their gates. `relative_lift`,
`classification_probability`, and `performance_ranking` remain
`available=false`. This is a valid outcome, not a defect: the measurement and
rubric layers stay enabled.

## Resolution

The original blockers were described as missing environment dependencies. That
description was wrong. Four code and configuration defects had to be fixed
first, and together they show the v4 pipeline had never been executed
end-to-end.

### 1. The pinned model revisions did not exist

`config/v4/hook-prompts.yaml` and `config/model-lock.json` pinned CLIP to
`e91430347874122ad65a4e49a400938b70023ee4`. That commit returns HTTP 404 from
the Hugging Face Hub. The `intfloat/multilingual-e5-small` pin
(`e4ce9877ab69e6e2e757a39aed19047f71d8926a`) was also a 404. Both carried
`"sha256": "locked_at_bootstrap"` placeholders, so neither had ever been
verified. No download could have satisfied either pin.

Repinned to the verified head commits: CLIP
`3d74acf9a28c67741b2f4f2ea7635f0aaf6f0268`, e5
`614241f622f53c4eeff9890bdc4f31cfecc418b3`.

### 2. The CLIP encoder used a removed API

`transformers>=5` returns `BaseModelOutputWithPooling` from
`get_text_features`/`get_image_features` instead of a tensor.
`src/thumbnail_signal/v4/semantics.py` now reads the projected embedding from
`pooler_output`, verified bit-identical to
`visual_projection(vision_model(...).pooler_output)`. The helper accepts both
the 4.x and 5.x shapes.

### 3. Causal labels counted simultaneous uploads as prior history

`build_causal_targets` ordered uploads by `(published_at, video_id)` and treated
everything earlier in that order as history. Channels publishing catalog batches
at one identical second therefore had a tied sibling counted as prior history.
`audit_chronological_leakage` reported 90 findings, all exact ties, and
`run_v4_experiment.py` asserts that audit is empty — so the study could not have
started. Baselines now require strictly earlier uploads. No row lost
eligibility.

### 4. Rolling folds split groups of tied timestamps

`rolling_chronological_folds` cut each channel on `linspace` index boundaries,
placing a simultaneous upload in train and its twin in test.
`audit_fold_chronology` reported 6 findings, all exact ties. Fold boundaries now
advance past tied timestamps.

Each fix is recorded with its reason in the `reseals` list of
[`artifacts/v4/implementation-manifest.json`](../../../artifacts/v4/implementation-manifest.json).
No gate, threshold, or weight was changed.

## Built references

| Artifact | Result |
|---|---|
| `semantic-reference.npz`, `clip-embeddings.npz` | 42,488 rows, 0 decode failures |
| `ocr-reference.npz` | 35,460 text-bearing rows recognized, 0 failures |
| `niche-rubric-reference.json` | 13 niches, quartile bands for 7 criteria plus overall |

Tesseract 5.5.3 supplies OCR. `view_labels_used` is false for every reference.

## Evaluation result

Eligible rows: 28,306 across 390 channels. Mean fold MAE, entire-channels-held-out:

| Ablation | Features | Primary MAE | Secondary MAE |
|---|---:|---:|---:|
| channel history and age | 3 | **0.8279** | **0.8085** |
| channel, duration, category, title | 529 | 0.8576 | 0.8277 |
| baseline plus rubric | 537 | 0.8581 | 0.8278 |
| baseline plus embeddings and interactions | 1553 | 0.8980 | 0.8703 |
| full multimodal | 1585 | 0.8995 | 0.8718 |

The one-standard-error rule selected `channel_history_and_age`, a three-feature
model containing **no thumbnail information at all**. Every thumbnail-bearing
ablation scored worse than it, and error grew monotonically as thumbnail
features were added.

Gate outcomes:

| Gate | Primary | Secondary |
|---|---|---|
| Regression (≥5% MAE improvement) | fail — 3.46% | fail — 2.24% |
| Ranking | pass | fail — +0.0194 improvement, needs ≥0.02 |
| Calibration | pass — ECE 0.023 | pass |
| Permutation controls | not evaluable | not evaluable |

Two cautions on reading this table:

- The ranking pass in the primary regime is **not** evidence that thumbnails
  work. The selected candidate carries no image features, so what passed is
  "channel history ranks better than title embeddings."
- The permutation controls could not run for the same reason: there is no image
  interaction in the selected model to shuffle. An unevaluable control is
  recorded as not passed.

## Remaining blocked item

No versioned v4 inference bundle is published, and none should be. There is no
evaluated model whose output gates passed. This item stays blocked.

## Deliberate scope and evidence limitations

Unchanged, and not clearable with the current public dataset:

- The rubric has no human-validation study. It remains labeled
  **"Provisional research-informed design score."**
- Public views are an associational proxy and cannot establish the causal effect
  of a thumbnail or substitute for click-through rate.
- OAuth, owner CTR, and YouTube A/B-test imports are not implemented.
- Uploads younger than 14 days show as `too_early_to_grade`.
- Long-form grading excludes videos of 180 seconds or less.
- A video needs at least 20 earlier eligible uploads for a causal-history label.

## Verification not completed locally

The six Playwright scenarios were discovered but not executed interactively; no
in-app browser instance was available. Production build, TypeScript, ESLint,
backend contracts, and HTTP route rendering passed, and the Python suite is at
38 passing. The CI workflow at [`v4-quality.yml`](../../../.github/workflows/v4-quality.yml)
installs Chromium and runs the Playwright and accessibility suite.
