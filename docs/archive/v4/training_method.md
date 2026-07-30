# V4.1 Training Method

> **Archived.** This is the training record for the earlier performance model,
> retained for reproducibility.

This document describes how the released Thumbnail Signal V4.1 empirical model
was trained, selected, evaluated, calibrated, packaged, and connected to the
application.

It covers the empirical predictor. The seven-criterion design rubric is a
separate, provisional review layer documented in
[`rubrics.md`](rubrics.md).

## Release snapshot

| Item | Released value |
|---|---|
| Model version | `4.1.0` |
| Release status | `RELEASED` |
| Evaluation snapshot | 2026-07-26 |
| Eligible training targets | 28,306 |
| Channels | 390 |
| Thumbnail reference corpus | 42,488 |
| Selected ablation | `adaptive_history_plus_relative_thumbnail` |
| Estimator | Fixed 50/50 Ridge + LightGBM Huber blend |
| Selected feature count | 59 |
| Primary evaluation | Five-fold entire-channel holdout |
| Secondary evaluation | Five-fold rolling chronology |
| Bootstrap resamples | 2,000 |
| Public outputs | Relative lift, calibrated class probability, candidate ranking |
| Inference bundle SHA-256 | `6b2a793d269d9928b83b967843b2537a9c7612d20de1d7fbe386fdc188b8e835` |

The release evidence is stored in
[`artifacts/v4/release.json`](../../../artifacts/v4/release.json), and the runtime model
is stored in
[`artifacts/v4/inference-bundle.json`](../../../artifacts/v4/inference-bundle.json).

## The training pipeline

```mermaid
flowchart LR
    A[Public channel histories] --> B[Long-form eligibility]
    B --> C[Strictly earlier 20–50 upload baseline]
    C --> D[Log relative-performance target]
    E[42,488 cached thumbnails] --> F[Structural, semantic, and OCR references]
    D --> G[Six identical-fold ablations]
    F --> G
    G --> H[One-standard-error selection]
    H --> I[Two evaluation regimes]
    I --> J[Regression, ranking, calibration, and controls]
    J --> K[Sealed release artifact]
    K --> L[Checksum-verified data-only bundle]
```

The pipeline was designed so that an offline score could not silently become a
product feature. Evaluation had to pass first, then a separate packager had to
publish a versioned bundle, and the runtime still had to verify that bundle and
the request’s feature coverage.

## Step 1 — Freeze the inputs and evaluation date

V4 was built beside the preserved V3 evidence rather than rewriting it. The
experiment uses the fixed evaluation timestamp:

```text
2026-07-26T07:57:55.550646+00:00
```

That timestamp controls video age and prevents a rerun on a later date from
silently changing eligibility or labels.

The experiment runner requires all of these inputs before it will start:

- `artifacts/data/training_set.json`
- `artifacts/data/enriched_videos.json`
- `artifacts/diagnostics/structural-cache.npz`
- `artifacts/v4/semantic-reference.npz`
- `artifacts/v4/ocr-reference.npz`
- `artifacts/v4/clip-embeddings.npz`
- `artifacts/v4/niche-rubric-reference.json`

It verifies row counts and video-ID alignment across the feature artifacts.
Matrix and file hashes are written into the release evidence.

## Step 2 — Define which videos can be graded

A video is eligible for the V4 empirical target only when it:

- has public view and publication data;
- is longer than 180 seconds;
- is at least 14 days old at the frozen evaluation date;
- has at least 20 strictly earlier eligible uploads from the same channel.

Videos that are too new can still appear in the product as
`too_early_to_grade`; they simply cannot supply a training target yet.

The requirement for strictly earlier history is literal. If two uploads share
the same publication second, neither can serve as history for the other.
Chronology audits reject future or simultaneous records in a target’s baseline.

Applying the V4 eligibility and history requirements reduced the 42,488-item
measurement corpus to **28,306 labelled rows across 390 channels**.

## Step 3 — Estimate each channel’s expected views

For every eligible upload, the target builder takes the previous 20 to 50
eligible uploads from the same channel.

It then:

1. transforms historical public views with `log1p`;
2. transforms historical upload age with `log1p`;
3. fits a low-capacity line from log age to log views;
4. predicts expected views at the target upload’s age;
5. clips that prediction to the historical 5th–95th percentile range.

The clipping protects the baseline from extreme extrapolation when the history
has little age variation.

No thumbnail, title, future upload, or current outcome enters this expected-view
baseline.

## Step 4 — Construct one continuous target

The model predicts:

```text
y = log((views + 1) / (expected_baseline_views + 1))
```

This target has a direct public interpretation:

```text
relative_lift = exp(y_hat) - 1
```

For example, if the age-adjusted baseline is 100,000 views and the upload
receives 125,000, then:

```text
y ≈ log(125,001 / 100,001) ≈ 0.223
relative_lift ≈ +25%
```

The model is therefore not predicting raw popularity. It predicts performance
relative to what the same channel’s earlier history suggests.

The same continuous output supports three display classes:

| Observed or predicted ratio | Class |
|---|---|
| Below `0.75` | `underperform` |
| `0.75` through `1.25`, inclusive | `neutral` |
| Above `1.25` | `outperform` |

These classes are derived from the regression output. V4 does not train three
separate classifiers.

## Step 5 — Build frozen thumbnail measurements

V4 creates versioned reference measurements over all **42,488 thumbnails**.
The builders do not use view labels.

### Structural reference: 24 dimensions

The structural block measures:

- saliency coverage, concentration, focal regions, and centroid placement;
- figure-ground color, lightness, chroma, and boundary separation;
- small-screen structural survival;
- JPEG density and region-count clutter;
- detected faces and their size, location, and confidence;
- detected text area, height, placement, and badge collision.

The frozen artifact is
`artifacts/diagnostics/structural-cache.npz`.

### Semantic reference: 4 dimensions

The semantic builder uses:

```text
openai/clip-vit-base-patch32
revision 3d74acf9a28c67741b2f4f2ea7635f0aaf6f0268
```

CLIP remains frozen; it is not fine-tuned on performance labels. It measures:

- image-title alignment;
- positive-versus-negative visual-hook prompt contrast;
- selected-niche similarity;
- similarity to recent thumbnails from the same channel.

The semantic build contains 42,488 rows, zero decode failures, and explicitly
records `view_labels_used: false`.

### OCR reference: 2 dimensions

Tesseract `5.5.3`, sparse-text mode (`psm 11`), supplies:

- short word-count fit;
- non-duplication between visible thumbnail text and the title.

The build recognized all 35,460 text-bearing rows without substituting title
text or detector boxes when OCR was unavailable.

### Niche reference

The rubric reference contains general and niche-specific score distributions
for 13 categories. These are used to construct contextual bands, not to train
the release target.

## Step 6 — Build chronology-safe channel-relative features

V3 showed that absolute thumbnail style transferred poorly between creators.
V4.1 therefore compares each thumbnail with its own channel’s previous 20
measured thumbnails.

The current measurement minus the historical mean becomes a raw delta. The
pipeline also computes clipped z-score summaries such as:

- mean and maximum absolute z-score;
- fraction of dimensions more than one or two standard deviations away;
- mean and maximum absolute raw delta;
- reference coverage.

Only earlier thumbnails enter these calculations.

V4.1 also summarizes the previous 20 known relative-performance outcomes:

- mean, median, standard deviation, and latest value;
- trailing means and medians over 3, 5, and 10 uploads;
- recency-weighted mean and linear trend;
- short-minus-long trend;
- positive, outperform, and underperform fractions;
- mean absolute outcome and history coverage.

These are channel-history features, not pixels. Their inclusion is why V4.1
must be described as a **contextual performance model**, not an image-only
model.

## Step 7 — Compare six ablations on identical folds

All candidates use the same rows and outer folds.

| Ablation | Features | Contents |
|---|---:|---|
| `channel_history_and_age` | 3 | Log age, expected baseline views, history coverage |
| `channel_duration_category_title_topic` | 529 | History, duration, category, frozen title embedding |
| `baseline_plus_rubric` | 537 | Declared baseline plus seven criterion scores and overall rubric score |
| `baseline_plus_frozen_embeddings_and_interactions` | 1,553 | Baseline plus image embeddings and elementwise image-title interactions |
| `full_multimodal` | 1,585 | Embeddings, interactions, rubric, and structural measurements |
| `adaptive_history_plus_relative_thumbnail` | 59 | History, duration, prior outcomes, and earlier channel-relative thumbnail measurements |

The declared release baseline is
`channel_duration_category_title_topic`. The non-adaptive ablations use a
standardized Ridge regression with default experiment alpha `10.0`.

The 59 released features break down as:

| Feature family | Count |
|---|---:|
| History and expected baseline | 3 |
| Duration | 1 |
| Earlier performance summaries | 18 |
| Current-minus-prior raw thumbnail measurements | 30 |
| Relative-thumbnail summary statistics | 7 |
| Total | **59** |

## Step 8 — Fit the fixed V4.1 blend

The released prediction is:

```text
y_hat = 0.5 × Ridge_history + 0.5 × LightGBM_adaptive
```

### History anchor

The first component receives only:

- log upload age;
- log expected baseline views;
- prior-upload coverage.

It applies median imputation, standardization, and Ridge regression with
`alpha = 1000.0`.

The strong regularization makes this component a stable anchor that is
difficult to move with noisy context.

### Adaptive component

The second component receives all 59 adaptive features. It is a low-capacity
LightGBM regressor with:

| Parameter | Value |
|---|---:|
| Objective | Huber |
| Trees | 350 |
| Learning rate | 0.025 |
| Maximum depth | 4 |
| Leaves | 15 |
| Minimum child rows | 100 |
| L1 regularization | 1.0 |
| L2 regularization | 10.0 |
| Column sample | 0.9 |
| Random seed | 20260726 |

Huber loss reduces the influence of extreme public-view outcomes, while the
depth, leaf, and child-row limits constrain memorization.

The 50/50 weights are fixed in the versioned configuration. They are not chosen
per request or adjusted for favorable examples.

## Step 9 — Evaluate in two different ways

### Primary: entire channels held out

Five-fold `GroupKFold` keeps every evaluated channel completely outside that
fold’s global model fit.

This asks:

> Does the learned relationship transfer to creators that were not used for
> fitting?

The channel-overlap audit must return no findings before training proceeds.

### Secondary: rolling chronology

Five expanding-window folds repeatedly train on older rows and evaluate later
uploads.

Within a channel:

- training timestamps must be strictly earlier than test timestamps;
- fold boundaries advance past tied publication timestamps;
- earlier uploads may provide live-style context;
- later outcomes never influence earlier targets or training rows.

This asks:

> Does the model still work when predicting forward through time?

The secondary regime evaluates 21,027 rows across 337 channels. Calibration
uses 16,958 of those rows because the earliest chronological fold has no prior
out-of-fold residuals available for leakage-safe calibration.

## Step 10 — Select with the one-standard-error rule

For each ablation, the runner stores five primary and five secondary fold MAEs.
Selection uses primary-fold mean MAE.

The one-standard-error rule:

1. finds the model with the lowest mean MAE;
2. adds that model’s fold standard error to create an acceptance threshold;
3. walks the declared complexity order;
4. selects the simplest model whose mean MAE is within that threshold.

For the released run:

```text
best mean model: adaptive_history_plus_relative_thumbnail
one-standard-error threshold: 0.820491
selected model mean MAE: 0.804973
```

The adaptive model was both the best mean model and the selected model.

## Step 11 — Convert regression residuals into probabilities

Class probabilities come from empirical out-of-fold residuals:

```text
residual = actual_y - predicted_y
```

For each predicted value, the calibrated residual distribution estimates the
probability of landing below `0.75×`, inside the neutral band, or above
`1.25×`.

Calibration is kept leakage-safe:

- channel-holdout folds calibrate a test fold using other out-of-fold rows;
- rolling folds calibrate only from earlier out-of-fold test blocks.

The published bundle stores 28,306 channel-holdout residuals as data.

## Step 12 — Apply the release gates

Both evaluation regimes must pass.

### Regression gate

- candidate MAE must improve at least 5% over the declared baseline;
- the paired bootstrap interval for relative improvement must exclude zero.

### Ranking gate

- pairwise accuracy must be at least `0.58`;
- improvement over baseline must be at least `0.02`;
- the candidate lower bound must exceed `0.50`;
- the paired improvement lower bound must exceed zero.

### Calibration gate

- multiclass Brier score must beat the baseline;
- expected calibration error must be at most `0.10`.

### Negative-control gate

- shuffling relative thumbnail measurements must remove their incremental gain
  against a matched nonvisual adaptive model;
- mismatching titles and images must not improve on the correctly paired
  selected model.

Each public output is independently gated:

| Output | Required evidence |
|---|---|
| Relative lift | Regression + controls in both regimes |
| Class probabilities | Regression + calibration + controls in both regimes |
| Performance ranking | Regression + ranking + controls in both regimes |

## Step 13 — Learn from the first V4 result

The first completed V4 study did not ship a predictor. It selected the
three-feature channel-history model, and the thumbnail-bearing ablations made
performance worse. Both evaluation regimes failed the full release contract, so
no bundle was published.

V4.1 did not lower a gate. It added one preconfigured hypothesis to the same
ablation framework:

- retain the rank-strong, highly regularized history model;
- add strictly earlier performance context;
- replace absolute thumbnail style with deviations from the previous 20
  thumbnails;
- use robust low-capacity boosting;
- blend the two components at fixed equal weight.

That candidate passed the unchanged gates in both regimes and became the
released model.

## Step 14 — Fit the final model and package it safely

After both regimes passed, the packager:

1. rebuilt the aligned history and 59-feature adaptive matrices;
2. reproduced out-of-fold channel-holdout predictions for calibration;
3. fit the final Ridge and LightGBM components on all 28,306 eligible rows;
4. serialized Ridge arrays and LightGBM’s data-only text representation;
5. stored the calibration residuals and exact feature schema;
6. wrote the bundle atomically;
7. calculated its SHA-256 digest;
8. updated the release artifact to `RELEASED`.

The runtime does not load a pickle or arbitrary executable model object.

Before inference it verifies:

- project-local bundle path;
- published release state;
- supported schema;
- model-version match;
- SHA-256 checksum;
- feature-name and model-column alignment;
- finite scaler and coefficient arrays;
- non-negative blend weights summing to one.

A live request must also provide:

- **100% history-feature coverage**;
- **at least 90% total released-feature coverage**.

If any condition fails, prediction is withheld while rubric and measurement
outputs remain available.

For a new candidate, the current application predicts at a **14-day horizon**
using the channel’s available eligible history.

## Reproducing the V4.1 pipeline

The following commands may be expensive and may replace versioned artifacts.
The committed release files are the safer source when retraining is not the
goal.

```bash
uv run python scripts/build_v4_semantic_reference.py --allow-download
uv run python scripts/build_v4_ocr_reference.py
uv run python scripts/build_v4_niche_reference.py
uv run python scripts/run_v4_experiment.py --force
uv run python scripts/package_v4_inference_bundle.py --force
```

Run the quality ratchet with:

```bash
bash scripts/check_v4_quality.sh
```

It covers Ruff lint and formatting, MyPy, the Python test suite, frontend lint
and type checks, the production build, Playwright workflows, and accessibility
checks in CI.

## Training-method limitations

- The target is public views, not CTR or impressions.
- The study is retrospective, not a prospective test on future publications.
- Relative thumbnail features require a sufficiently measured channel history.
- Prior outcomes and baseline history are important parts of the model; this is
  not an image-only causal-effect estimator.
- Absolute image embeddings and the provisional rubric performed worse in the
  tested ablation ladder.
- The release gates establish performance on this frozen corpus and target,
  not universal reliability for every channel.
- Real owner analytics or randomized thumbnail experiments would provide a
  more direct target.

## Source map

- [`config/v4/empirical.yaml`](../../../config/v4/empirical.yaml) — target, model, folds,
  gates, and thresholds
- [`src/thumbnail_signal/v4/labels.py`](../../../src/thumbnail_signal/v4/labels.py) —
  strictly historical target construction
- [`src/thumbnail_signal/v4/context.py`](../../../src/thumbnail_signal/v4/context.py) —
  prior-outcome and channel-relative features
- [`src/thumbnail_signal/v4/evaluation.py`](../../../src/thumbnail_signal/v4/evaluation.py)
  — folds, audits, bootstraps, calibration, and gates
- [`src/thumbnail_signal/v4/experiment.py`](../../../src/thumbnail_signal/v4/experiment.py)
  — Ridge and adaptive-model fitting
- [`scripts/run_v4_experiment.py`](../../../scripts/run_v4_experiment.py) — identical-fold
  ablation runner and sealed evaluation
- [`scripts/package_v4_inference_bundle.py`](../../../scripts/package_v4_inference_bundle.py)
  — final fitting and safe bundle publication
- [`src/thumbnail_signal/v4/inference.py`](../../../src/thumbnail_signal/v4/inference.py)
  — verified runtime loading and feature-coverage checks
- [`artifacts/v4/release.json`](../../../artifacts/v4/release.json) — released metrics,
  controls, gates, hashes, and availability
