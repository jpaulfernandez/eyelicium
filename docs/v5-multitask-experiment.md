# V5 multi-task classification and regression experiment

## Status

**Experimental and research-only.**

This track adds supervised classification and supervised regression without
changing the active V5 thumbnail-review contract. The fixed V5 rubric remains
the creator-facing decision layer. `POST /v5/analyses` returns the regression
value only inside a separately labelled, non-decision-grade research trace; it
cannot change the framework score, percentile, verdict, or recommendations.

## Research question

Can a small shared representation support two explicit supervised tasks from a
thumbnail and proposed title?

1. **Classification:** predict the official YouTube video category recorded in
   `snippet.categoryId`.
2. **Regression:** estimate the existing continuous, causal-history target:

   ```text
   y = log((views + 1) / (expected prior-channel views + 1))
   ```

The category task supplies semantic auxiliary supervision. The regression task
keeps the earlier performance question. The category label is not derived from
the regression target, and neither target is the V5 framework score.

## Why this is new here

Earlier project stages evaluated classification and regression separately:

- V3 used logistic regression and LightGBM classification.
- V4 and the archived V5 cold-start experiment used Ridge and LightGBM
  regression, then derived performance classes from regression predictions.

This experiment is the first implemented shared-trunk model with a trained
classification head and a trained regression head optimized jointly.

## Label provenance

`scripts/backfill_youtube_categories.py` retrieves official category IDs from
the YouTube Data API. It writes
`artifacts/v5/youtube-category-labels.json` as a sidecar. It does not modify the
locked training or enriched-video JSON files, so the active V5 artifact hashes
remain valid.

The sidecar records:

- source endpoint and field;
- input hashes;
- category titles;
- resolved and unresolved video IDs;
- whether the requested corpus was completely attempted.

Project search-query category tags are not used as classification ground truth.

## Inputs and architecture

Only cold-start information is used as model input:

- frozen CLIP image embedding;
- frozen CLIP title embedding;
- structural measurements;
- label-free semantic measurements;
- OCR measurements;
- title surface measurements.

Each embedding is compressed to 32 fold-fitted principal components. Missing
measurements are imputed and all combined values are standardized inside the
outer training fold.

```text
image and title evidence
          |
    shared bottleneck
       /        \
category head   performance head
cross-entropy   Huber regression
```

The two losses use learned homoscedastic task-uncertainty weights. Encoders stay
frozen and the trainable network remains deliberately small.

## Leakage controls

- Outer evaluation uses stratified group K-fold by channel.
- No channel appears in both training and test rows of a fold.
- PCA, imputation, and scaling are fitted only on each outer training fold.
- Channel identity, channel history, views, likes, and comments are prohibited
  model inputs.
- Channel history is used only to construct the external regression target.
- Category-conditioned semantic features are excluded. In particular,
  `clip_visual_hook`, `clip_niche_similarity`, and recent-channel similarity
  cannot enter the classifier or regressor.
- The creator-confirmed category and collection-query category are not model
  inputs.
- V5 framework bands and scores are not training labels.

## Baselines and metrics

Classification comparisons:

- class-prior dummy classifier;
- class-weighted multinomial logistic regression;
- shared-trunk multi-task classifier.

Reported classification metrics include macro F1, balanced accuracy, top-2
accuracy, one-vs-rest macro ROC AUC, log loss, multiclass Brier score,
calibration error, per-class metrics, and the confusion matrix.

Regression comparisons:

- global-median dummy regressor;
- Ridge regression;
- shared-trunk multi-task regressor.

Reported regression metrics include MAE, RMSE, R², Spearman correlation, and
within-channel pairwise accuracy.

## Reproduce

Backfill official category labels:

```bash
uv run python scripts/backfill_youtube_categories.py
```

Run the canonical experiment and package the research bundle:

```bash
uv run python scripts/run_v5_multitask_experiment.py --device auto
```

Run focused tests:

```bash
uv run pytest -q tests/test_v5_multitask.py
```

Canonical outputs:

- `artifacts/v5/youtube-category-labels.json`
- `artifacts/v5/multitask-evaluation.json`
- `artifacts/v5/multitask-model.pt`
- `artifacts/v5/multitask-preprocessor.joblib`

## Product boundary

Successful classification now powers a separately labelled official-category
suggestion, but the creator must still confirm the V5 category. Regression is
connected only as a collapsed research trace with its failed product gate shown
beside it. Completing both supervised tasks satisfies a methodological
classification-and-regression requirement; it does not by itself justify a
performance claim.

## Results

The canonical five-fold, three-seed run completed on 28,295 rows from 390
channels. Thirteen official YouTube categories met the predeclared support
thresholds. Eleven rows were excluded: one unresolved video and ten rows from
an under-supported category.

### Classification

| Model | Accuracy | Balanced accuracy | Macro F1 | Macro OvR ROC AUC | Top-2 accuracy |
|---|---:|---:|---:|---:|---:|
| Class prior | 0.2372 | 0.0769 | 0.0295 | 0.4717 | 0.4075 |
| Logistic regression | 0.4854 | 0.5603 | 0.5006 | 0.8832 | 0.7120 |
| **Multi-task shared trunk** | **0.5353** | **0.6113** | **0.5639** | **0.8986** | **0.7479** |

The shared model improves macro F1 by 0.0632 over the separately trained
logistic baseline. Its expected calibration error is 0.2012, so category
probabilities should not yet be presented as confidence claims. The predicted
label is useful as a suggestion that still requires creator confirmation.

### Regression

| Model | MAE | RMSE | R² | Spearman | Pairwise accuracy |
|---|---:|---:|---:|---:|---:|
| Global median | 0.8267 | 1.1345 | -0.0024 | -0.0018 | 0.5000 |
| Ridge regression | 0.8324 | 1.1336 | -0.0009 | 0.0561 | 0.5258 |
| **Multi-task shared trunk** | **0.8248** | **1.1314** | **0.0030** | **0.0755** | **0.5328** |

The multi-task regressor improves MAE by 0.91% over Ridge but only about 0.22%
over the global-median predictor. R² remains effectively zero. The regression
head is a real trained and evaluated regressor, but this result does not support
shipping a thumbnail-performance prediction.

### Decision

- The project now contains explicit supervised classification and regression.
- The new multi-task method improves category classification over its linear
  baseline.
- Regression remains an honest negative or near-null result.
- Active V5 stays a deterministic framework review. V5.1 exposes both heads in
  an `experimental_model` layer, while public performance prediction remains
  disabled because the regression gate failed.

Exact fold records, per-class metrics, confusion matrices, task weights, source
hashes, and packaged-model hashes are sealed in
`artifacts/v5/multitask-evaluation.json`.
