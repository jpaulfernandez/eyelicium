# Model training, inference, and thumbnail comparison

This document explains what Eyelicium trains, what it only calibrates, how
classification and regression are applied, and how the application compares
two thumbnail drafts.

## Short answer

Eyelicium does not use one model for every result. It has four deliberately
separate layers:

1. **V5 fixed design review:** pretrained computer vision and semantic
   measurements are combined with a fixed seven-criterion rubric. This layer
   is calibrated against category reference distributions; it is not trained
   to predict CTR or views.
2. **V5.1 multi-task model:** a small supervised neural network has a category
   classification head and a relative-performance regression head.
   Classification supports a category suggestion. Regression is exposed only
   as a research trace because its held-out result is too weak for decisions.
3. **First-look attention model:** a position-controlled human-choice model
   estimates whether visual evidence leans toward thumbnail A or B on mobile
   and desktop.
4. **Legacy performance classifier:** a logistic classifier was evaluated for
   candidate scoring and pairwise ranking. It failed the predeclared product
   gate, so its public winner-selection behavior is disabled.

The fixed V5 score, category suggestion, regression trace, and attention result
must not be interpreted as the same quantity.

## End-to-end architecture

```text
image + title + creator-selected category
                  |
                  +--> structural CV, OCR, and frozen CLIP measurements
                  |          |
                  |          +--> fixed V5 rubric
                  |          |       |
                  |          |       +--> category percentile and design review
                  |          |
                  |          +--> V5.1 shared neural network
                  |                  |
                  |                  +--> classification: category suggestions
                  |                  +--> regression: research-only trace
                  |
two images -------+--> first-look attention comparison
                             |
                             +--> mobile lean, desktop lean, or too close
```

The important product boundary is:

```text
classification output ──> category-fit reading and suggestion
regression output ──────> collapsed research disclosure only

neither output ─────────> V5 rubric score, band, verdict, or recommendations
```

## Data and feature preparation

The frozen design-reference corpus contains 42,488 thumbnails from 413
channels. Each row can include:

- a cached thumbnail;
- the proposed or published title;
- structural computer-vision measurements;
- OCR and text-region measurements;
- frozen CLIP image and title embeddings;
- YouTube metadata used only by supervised research tracks.

The active V5 design reference explicitly excludes view and performance labels.
The supervised V5.1 experiment uses 28,295 supported rows from 390 channels
after applying category-label support requirements.

### Structural and text evidence

OpenCV-based extraction measures evidence such as:

- feed-size legibility and edge retention;
- saliency concentration and visual hierarchy;
- foreground/background color separation;
- clutter and region counts;
- brightness, contrast, saturation, colorfulness, and detail;
- text area, text bands, OCR word count, and title duplication;
- skin-region proxies used conservatively as image measurements.

### Semantic evidence

A pinned, pretrained CLIP encoder produces image and title embeddings. It is
not fine-tuned on views. The embeddings support:

- image-title alignment;
- category similarity;
- fixed visual-hook prompt contrast;
- the inputs to the experimental classification and regression network.

## Active V5 design review

The active creator-facing score is a deterministic weighted rubric configured
in `config/v5/rubric.yaml`.

| Criterion | Weight |
|---|---:|
| Small-screen readability | 20% |
| Visual hierarchy | 15% |
| Subject separation | 15% |
| Controlled clutter | 15% |
| Title-thumbnail complementarity | 20% |
| Emotional or visual hook | 10% |
| Category fit | 5% |

The process is:

1. Extract the available structural, OCR, and semantic measurements.
2. Convert measurements into criterion scores using frozen reference
   distributions.
3. Combine available criteria using the fixed weights.
4. Compare the overall result with the selected category's reference
   distribution using a midrank percentile.
5. Report the result as `needs_attention`, `mixed`, or `strong`.
6. Withhold the overall result if measurement coverage is below 80%.

The category changes the comparison distribution, not the criterion weights.
No supervised classifier or regressor produces the V5 framework score.

## V5.1 supervised multi-task model

### Training targets

The model has two jointly trained heads.

#### Classification target

Classification predicts the official YouTube `snippet.categoryId`.

This is a 13-class problem in the canonical experiment. Search-query category
tags and the creator's selected review category are not used as ground-truth
labels or model inputs.

#### Regression target

Regression estimates a channel-normalized view residual:

```text
y = log((views + 1) / (expected prior-channel views + 1))
```

A positive value means the video performed above its historical channel
baseline; a negative value means it performed below that baseline. Channel
history is used to construct the target, but channel identity, historical
metrics, and view counts are prohibited inference inputs.

This is not a CTR target and does not establish that the thumbnail caused the
observed performance.

### Model inputs

Only cold-start information available before publication enters the model:

- frozen CLIP image embedding;
- frozen CLIP title embedding;
- structural image measurements;
- category-independent semantic measurements;
- OCR measurements;
- title length, word count, casing, digits, and punctuation.

Category-conditioned semantic measurements, channel identity, channel history,
engagement counts, V5 scores, and V5 bands are excluded.

For every training fold:

1. Missing image, title, and auxiliary measurements are imputed.
2. Image embeddings are reduced to 32 PCA components.
3. Title embeddings are reduced to 32 PCA components.
4. The combined feature vector is standardized.
5. Imputation, PCA, and scaling are fitted only on the training portion of the
   fold.

### Network and optimization

```text
combined input
     |
Linear(input, 96) -> LayerNorm -> GELU -> Dropout
     |
Linear(96, 48) -> GELU -> Dropout
     |
     +--> Linear(48, 13): category logits
     |
     +--> Linear(48, 1): performance residual
```

Training uses:

- PyTorch;
- class-weighted cross-entropy for classification;
- Smooth L1/Huber loss for regression;
- learned homoscedastic task-uncertainty weights to combine both losses;
- AdamW with a 0.001 learning rate and 0.0001 weight decay;
- gradient clipping at 1.0;
- 25 epochs and a batch size of 512;
- three seeds: 17, 29, and 43.

### Evaluation and leakage control

Evaluation uses five-fold stratified group cross-validation by channel. A
channel cannot appear in both training and validation within a fold. This
prevents a model from appearing accurate merely because it recognizes a
creator's recurring thumbnail style.

The canonical held-out results are:

| Task | Main result | Product interpretation |
|---|---:|---|
| Classification | 0.5639 macro F1; 0.7479 top-2 accuracy | Useful as a suggestion requiring creator confirmation |
| Regression | 0.0030 R²; 0.5328 within-channel pairwise accuracy | Near-null result; not decision-grade |

### Where classification is applied

At training time, the classification head learns official YouTube categories
using weighted cross-entropy.

At runtime:

1. `POST /v5/analyses` completes the fixed rubric measurements.
2. `analyse_candidate()` passes the in-memory measurements to
   `predict_experimental_model()`.
3. The packaged three-seed ensemble returns category probabilities.
4. Temperature calibration is applied.
5. The three highest-probability categories are returned as suggestions.
6. Probability mass associated with the creator-selected category is converted
   into a category-fit reading.

The application uses this output in:

- `report.category_fit`, which describes whether the thumbnail reads as
  typical for the selected category;
- `experimental_model.classification`, which contains up to three category
  suggestions and validation metrics;
- `technical.classification`, which exposes calibration and held-out metrics.

The creator's selected category remains authoritative. Classification does not
change the rubric score or automatically replace the selected category.

### Where regression is applied

At training time, the regression head learns the standardized log view-ratio
target using Huber loss.

At runtime, the same `POST /v5/analyses` request also executes the regression
head. The ensemble mean is returned as:

- `experimental_model.regression.estimate_log_ratio`;
- a direction: `above_baseline_signal`, `near_baseline_signal`, or
  `below_baseline_signal`;
- held-out R², MAE, Spearman correlation, pairwise accuracy, and uncertainty;
- `decision_grade: false`.

The frontend places this result in the **Experimental model check** and keeps
the detailed value inside a collapsed research disclosure. The technical panel
also reports the failed validation result.

Regression is not used to:

- select the V5 verdict;
- modify a rubric criterion;
- change the category percentile;
- produce recommendations;
- choose thumbnail A or B;
- claim expected CTR, views, or virality.

It is executed and documented so the negative result remains visible rather
than being hidden.

## How two thumbnails are compared

The `/ab-test` interface runs three analyses in parallel:

1. a complete V5 analysis for thumbnail A;
2. a complete V5 analysis for thumbnail B;
3. one first-look attention comparison using both images.

Both V5 analyses use the same title and selected category. The interface can
therefore compare the two fixed rubric profiles criterion by criterion without
turning the experimental regression estimates into a winner.

### First-look attention comparison

The attention model was trained from forced-choice human survey trials.
Participants selected the thumbnail that attracted their attention first.

Training uses a regularized conditional-logit model with:

- 19 visual image measurements;
- category controls;
- exact screen-position controls;
- separate mobile and desktop protocols;
- five-fold validation by fixed stimulus grid;
- participant/session bootstrap resampling.

No titles, views, CTR, or channel-performance labels enter this model.

For candidates A and B:

1. Extract the same 19 measurements from both images.
2. Compute a mobile and desktop reference score for each candidate.
3. Calculate `delta = features_A - features_B`.
4. Multiply the delta by the learned image coefficients.
5. Repeat the direction check across bootstrap coefficient samples.
6. Report A, B, or `too_close`, plus the measurements that drove the lean.

The model abstains when the score gap is below eight points or the bootstrap
direction is unstable. This result is an early attention association, not a
prediction of which video will perform better.

### Legacy predictive comparison

An earlier binary classifier learned whether a video outperformed its own
channel baseline. Training compared regularized logistic regression with
LightGBM using five-fold grouped cross-validation.

The selected logistic model reached:

- 0.5486 macro channel AUC;
- a 95% interval of 0.5354 to 0.5619;
- 0.5456 pooled within-channel pairwise accuracy.

The predeclared product gate required macro channel AUC of at least 0.58.
Because the model failed that gate, candidate scoring and predictive pairwise
comparison are disabled. The legacy endpoint abstains instead of announcing a
winner.

## Frameworks and libraries

| Layer | Framework or library | Role |
|---|---|---|
| Deep learning | PyTorch | Multi-task network training and inference |
| Semantic encoder | Hugging Face Transformers and CLIP | Frozen image and title embeddings |
| Traditional ML | scikit-learn | PCA, imputation, scaling, logistic and Ridge baselines, metrics, grouped validation |
| Gradient boosting | LightGBM | Legacy classifier and experimental baseline |
| Statistics | SciPy | Conditional-logit optimization and statistical measurements |
| Numeric/data | NumPy and Pandas | Feature matrices, artifacts, and analysis |
| Computer vision | OpenCV and Pillow | Image decoding and structural measurements |
| Model packaging | PyTorch artifacts and joblib | Versioned model and preprocessing bundles |
| API | FastAPI, Pydantic, and Uvicorn | Analysis endpoints and response contracts |
| Web application | Next.js, React, and TypeScript | Upload, comparison, and report interfaces |
| Testing | pytest and Playwright | Backend contracts and browser flows |
| Deployment | Modal | Hosted FastAPI runtime and model artifacts |

## Reproducing the model work

Prepare or verify the pinned semantic model:

```bash
uv run python scripts/prepare_v5_runtime.py --allow-download
```

Rebuild the label-free V5 category-reference manifest:

```bash
uv run python scripts/build_v5_category_reference.py
```

Backfill official YouTube category labels and run the V5.1 experiment:

```bash
uv run python scripts/backfill_youtube_categories.py
uv run python scripts/run_v5_multitask_experiment.py --device auto
```

Train the first-look attention model:

```bash
uv run python scripts/train_attention_model.py
```

Re-run the legacy predictive experiment:

```bash
uv run python scripts/train_model.py
```

Training commands overwrite versioned artifacts and should only be run when a
new experiment is intended. Normal application startup loads the already
packaged artifacts and does not retrain any model.

## Source map

- V5 contract: `config/v5/framework.yaml`
- Fixed rubric: `config/v5/rubric.yaml`
- V5.1 training configuration: `config/v5/multitask.yaml`
- V5.1 runtime configuration: `config/v5/multitask-runtime.yaml`
- V5.1 experiment runner: `scripts/run_v5_multitask_experiment.py`
- Multi-task model: `src/thumbnail_signal/v5/multitask.py`
- Multi-task runtime: `src/thumbnail_signal/v5/runtime.py`
- V5 response assembly: `src/thumbnail_signal/service/v5.py`
- V5 API route: `src/thumbnail_signal/service/main.py`
- A/B web flow: `web/src/app/ThisOrThatClient.tsx`
- Experimental result UI: `web/src/components/v5/ExperimentalModelCheck.tsx`
- Attention training: `scripts/train_attention_model.py`
- Attention comparison: `src/thumbnail_signal/attention/model.py`
- Legacy training and release gates: `scripts/train_model.py`

