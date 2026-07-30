# Thumbnail Signal — Final Run Report

**Specification**: v3.2
**Model version**: 0.1.0-real
**Trained**: 2026-07-26
**Release status**: `DIAGNOSTIC_ONLY`

## Outcome

The predictive release gate (G6) did not pass. The model finds a real but weak
signal, and under spec §29.2 the project ships the **diagnostic branch**:
channel analysis is deployed, candidate scoring and pairwise comparison are
disabled. Per the specification, this is a successful project outcome — the
model was measured honestly and the product reflects what it can support.

## Dataset

All figures are from live YouTube Data API collection. No synthetic records.

| Quantity | Value |
|---|---:|
| Labelled videos | 42,488 |
| Channels | 413 |
| Positive rate | 49.8% |
| Features per candidate | 34 |
| Minimum video age | 14 days |
| Minimum duration | 60s (Shorts excluded) |
| Minimum videos per channel | 8 |

**Label definition.** Within each channel, `log1p(views)` is regressed on
`log1p(age_days)`; the residual is the age-adjusted performance score, and
labels are a median split of those residuals. The target is therefore
*relative* performance against the channel's own baseline, which holds channel
size, topic, and audience fixed.

## Evaluation

GroupKFold(5) grouped by channel_id; all figures out-of-fold. Folds are split by channel, never by video: videos from
one channel share a creator and a thumbnail template, so a random split would
let the model memorise a channel's look and report accuracy it could not
reproduce on a new creator.

| Metric | Value |
|---|---:|
| Macro channel AUC | **0.5486** |
| 95% hierarchical bootstrap CI | [0.5354, 0.5619] |
| Pooled out-of-fold AUC | 0.5451 |
| Pairwise accuracy (1,252,851 within-channel pairs) | 0.5456 |
| Calibrated Brier score | 0.2483 |
| Channels above chance | 274 / 413 |

### Ablations

| Feature set | AUC | Pairwise |
|---|---:|---:|
| Image + title (34 features) | 0.5451 | 0.5456 |
| Image only | 0.5413 | 0.5388 |
| Title only | 0.5262 | 0.5301 |

Image and title contribute comparably, and neither alone reaches the combined
score. The margin over chance is small in every configuration.

## Release gates

| Gate | Result | Criterion |
|---|---|---|
| G5 — label permutation | **PASS** |  |
| G6 — predictive utility | **FAIL** | macro channel AUC >= 0.58 and lower 95% bound > 0.5 |
| G8 — calibration | **PASS** | ECE <= 0.1 and Brier better than constant prior |
| G9 — pairwise | **FAIL** | macro channel pairwise AUC >= 0.58, lower 95% bound > 0.5, ECE <= 0.1 |

### G5 confirms the signal is real

The pipeline was refit on 100 label shufflings performed within each
channel, preserving class counts. The null distribution centres on
0.4996 with a 99th percentile of 0.5071.
The observed 0.5486 sits above that percentile, so the
result is not an artefact of the split or of leakage.

### G6 explains why it does not ship as a predictor

G6 requires a macro channel AUC of at least 0.58. The measured
0.5486 falls short, though the lower confidence
bound (0.5354) does clear 0.50. In plain terms: given two videos from the
same channel, the model picks the better performer about
55% of the time against a 50% coin flip. That is
a genuine effect and far too weak to tell a creator which thumbnail to publish.

## What ships

| Surface | State |
|---|---|
| Channel diagnostic analysis | Enabled |
| Observed performance lineup | Enabled (measured, not predicted) |
| Descriptive lift table | Enabled |
| Candidate scoring | **Disabled** — `/v1/scores` abstains with a reason |
| Pairwise comparison | **Disabled** — `/v1/comparisons` always returns `too_close` |

## Limitations

- 413 channels is a small basis for generalising to arbitrary creators.
- Thumbnails explain a modest share of view variance; topic, timing, guests, and
  recommendation exposure dominate, and none are observable here.
- View counts are a proxy for click-through rate, which the Data API does not
  expose for third-party channels. Nothing here is a causal claim.
- Skin-tone segmentation stands in for face detection; it responds to any
  exposed skin and to some wood and sand tones, and is reported as such.

## Reproduction

```
uv run python scripts/enrich_statistics.py    # back-fill view statistics
uv run python scripts/deepen_channels.py      # expand channel upload histories
uv run python scripts/download_thumbnails.py  # cache thumbnails
uv run python scripts/train_model.py          # train, evaluate, run gates
uv run python scripts/write_final_report.py   # regenerate this report
```
