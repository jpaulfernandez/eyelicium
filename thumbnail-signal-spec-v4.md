# Thumbnail Signal v4

## Status

Version 4.1 is a measurement-first predictive release layered beside the
preserved v3.2 release. V1 API contracts and every v3 artifact remain readable
during migration. No V4.1 gate or threshold was lowered to publish the model.

## Product contract

Every response and screen separates three evidence layers:

1. `rubric`: a provisional research-informed design assessment.
2. `channel_context`: measured percentiles against recent creator history and,
   when available, a selected niche.
3. `performance_prediction`: empirical expected lift, probability, or ordering,
   returned only for outputs whose release gates pass.

The rubric is not validated, an industry standard, or a performance
prediction. Public views are an associational proxy for clicks. A failed
predictive study is a valid outcome and leaves measurement features enabled.

## Rubric

The seven declared dimensions and weights are:

| Criterion | Weight |
|---|---:|
| Small-screen readability | 20% |
| Visual hierarchy | 15% |
| Subject separation | 15% |
| Controlled clutter | 15% |
| Title-thumbnail complementarity | 20% |
| Emotional or visual hook | 10% |
| Channel or niche fit | 5% |

Structural values come from the existing saliency, figure-ground, clutter,
legibility, face, text geometry, safe-zone, and badge-collision measurements.
Semantic values come from the frozen CLIP revision declared in
`config/v4/hook-prompts.yaml`. OCR recognition supplies text duplication and
length checks. Face presence is never an automatic positive.

Each raw value becomes a signed percentile in a versioned reference
distribution. The sign follows the research claim, even when the 42,488-item
corpus associated performance with the opposite direction. Equal subfeature
weights apply except for complementarity (70% image-title alignment and 30%
OCR non-duplication) and channel fit (50% recent-channel similarity and 50%
niche similarity). A text-specific subfeature receives full credit when no
on-image text is detected.

The response reports measured inputs, formulas, evidence type, sources,
coverage, and corpus agreement for each criterion. `score_coverage` is the
declared weight of available measurements. The overall score is withheld below
80% coverage. Candidate rubric ordering requires an overall score for every
candidate and an identical set of measured dimensions. Bands use recent-channel
quartiles when that context exists, then fall back to the versioned niche
quartiles; without either reference, the band is explicitly unavailable.

## Empirical target and model

Eligible labels use long-form uploads over 180 seconds that are at least 14
days old. Newer uploads remain visible as `too_early_to_grade`.

For each channel, a video can be labelled only after at least 20 prior eligible
uploads. Expected views are estimated from the previous 20 to 50 uploads using
channel history and age, without thumbnail inputs or future observations:

`y = log((views + 1) / (expected_baseline_views + 1))`

One selected residual model produces all empirical outputs. It is a fixed 50/50
blend of a strongly regularized history Ridge model and a low-capacity
LightGBM Huber model. The adaptive component uses earlier channel outcomes,
duration, and the candidate thumbnail's deviation from the previous 20
thumbnail measurements. Relative lift is
`exp(y_hat) - 1`. Ratios below 0.75 are underperform, 0.75 through 1.25 are
neutral, and ratios above 1.25 are outperform. Probabilities are calibrated
from out-of-fold residuals. Candidate performance ordering sorts the same
predicted residual.

Six ablations run on identical folds:

1. Channel history and age.
2. Channel, duration, category, and title/topic.
3. Baseline plus rubric.
4. Baseline plus frozen embeddings and title-image interactions.
5. Full multimodal.
6. Adaptive history plus strictly earlier channel-relative thumbnail features.

The one-standard-error rule selects the simplest competitive regressor.
Primary evaluation holds out entire channels. Secondary evaluation predicts
newer uploads from older history. Older uploads from a held-out channel may
form inference context but never contribute global training labels.

## Release gates

Both evaluation regimes must pass before any public prediction. Each output is
gated independently.

- Regression MAE improves at least 5% over the title-and-channel baseline, with
  the paired 95% bootstrap interval excluding zero.
- Pairwise accuracy reaches 0.58, improves at least 0.02 over baseline, and
  both lower confidence bounds clear their nulls.
- Calibrated Brier score beats baseline and ECE is at most 0.10.
- Image shuffling must remove incremental thumbnail gain relative to the
  matched nonvisual adaptive-history model. A title-image mismatch must not
  improve on the correctly paired selected model.

## API

- `GET /v2/profiles/{channel}` returns the latest 40 long-form uploads,
  observed relative performance, rubric results, channel percentiles, and
  nullable predictions.
- `POST /v2/analyses` accepts one thumbnail, one shared title, a channel, and
  an optional niche override.
- `POST /v2/rankings` accepts two or three images under one title and channel
  context.

Responses use `rubric`, `channel_context`, `performance_prediction`, and
`evidence`. A failed gate sets `performance_prediction.available=false` and
names the artifact-backed reason. Image responses include normalized text and
face boxes, focal region, safe-zone and badge geometry, and a compact saliency
grid. User images are not stored.

## Release sequence

1. Freeze v3 evidence by checksum.
2. Publish this specification and its configuration.
3. Ship measurement and v2 API contracts.
4. Replace predictive marketing and redesign the UI.
5. Run the v4 ablation study.
6. Enable only outputs whose gates pass.
7. Publish a checksum-verified, data-only inference bundle.

## Reproduction commands

The semantic and OCR corpus references are explicit frozen artifacts. Missing
dependencies withhold their dimensions; no substitute values are permitted.

```bash
uv run python scripts/build_v4_semantic_reference.py --allow-download
uv run python scripts/build_v4_ocr_reference.py
uv run python scripts/build_v4_niche_reference.py
uv run python scripts/run_v4_experiment.py
uv run python scripts/package_v4_inference_bundle.py
```

`run_v4_experiment.py` refuses to start until both reference builders have
completed. It writes the release artifact only after identical-fold ablations,
both evaluation regimes, paired bootstrap intervals, calibration, and both
permutation controls finish. A passing evaluation still requires a versioned
inference bundle before any public prediction can become available. The
packager refuses to publish unless both regimes pass.
