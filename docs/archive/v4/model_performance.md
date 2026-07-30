# V4.1 Model Performance

> **Archived.** These results document the earlier public-views prediction
> experiment. The current creator report does not predict CTR, views, or video
> performance.

Thumbnail Signal V4.1 is a released contextual performance model. It estimates
how a long-form upload may perform relative to the same channel’s earlier
history.

The most useful plain-language summary is:

> V4.1 orders roughly six out of ten same-channel video pairs correctly. That
> is meaningful directional evidence, but it is still wrong about four times
> in ten.

It does not predict CTR, guarantee views, isolate the thumbnail’s causal effect,
or turn the provisional design rubric into a performance score.

## Current release state

| Item | State |
|---|---|
| Version | `4.1.0` |
| Experiment | `RELEASED` |
| Eligible study rows | 28,306 |
| Study channels | 390 |
| Entire-channel holdout | Passed |
| Rolling chronological evaluation | Passed |
| Relative lift | Available when runtime context verifies |
| Class probability | Available when runtime context verifies |
| Candidate performance ranking | Available when runtime context verifies |
| Inference artifact | Published and checksum verified |

All numbers below come from
[`artifacts/v4/release.json`](../../../artifacts/v4/release.json). The interface does not
use fallback metrics if that artifact is unavailable.

## What the model predicts

The target is:

```text
y = log((views + 1) / (expected_baseline_views + 1))
```

The expected baseline uses only earlier eligible uploads from the same channel.
The public lift is:

```text
relative_lift = exp(y_hat) - 1
```

V4.1 can expose:

1. a relative-lift estimate;
2. calibrated probabilities for `underperform`, `neutral`, and `outperform`;
3. an ordering of two or three candidates under shared channel and title
   context.

For a new candidate, the application currently uses a 14-day prediction
horizon.

## Headline evaluation

| Metric | Entire channels held out | Rolling chronological |
|---|---:|---:|
| Evaluated rows | 28,306 | 21,027 |
| Channels | 390 | 337 |
| Declared baseline MAE | 0.8576 | 0.8270 |
| V4.1 MAE | **0.8050** | **0.7848** |
| Relative MAE improvement | **6.13%** | **5.10%** |
| MAE-improvement 95% interval | [5.66%, 6.61%] | [4.54%, 5.66%] |
| Baseline pairwise accuracy | 56.81% | 56.69% |
| V4.1 pairwise accuracy | **59.88%** | **59.63%** |
| Pair-weighted improvement | **+3.07 points** | **+2.93 points** |
| Calibration rows | 28,306 | 16,958 |
| Baseline Brier | 0.6683 | 0.6607 |
| V4.1 Brier | **0.6356** | **0.6376** |
| Expected calibration error | **0.0093** | **0.0171** |
| Overall regime result | **Pass** | **Pass** |

Both regimes had to pass. A strong result in only one regime would have left
the relevant public outputs unavailable.

## How to read each metric

### Mean absolute error

MAE measures the average absolute miss in the log relative-performance target.
Lower is better.

The reported improvement compares V4.1 with the declared 529-feature baseline:

```text
channel + duration + category + frozen title/topic embedding
```

In the entire-channel test, error falls from `0.8576` to `0.8050`, a 6.13%
relative reduction. In the chronological test, it falls from `0.8270` to
`0.7848`, a 5.10% reduction.

An MAE of `0.8050` is **not** “80.5% accuracy.” It is an error measured in log
ratio units.

### Pairwise accuracy

For every comparable pair of videos from the same channel, pairwise accuracy
asks whether the model puts the stronger observed relative result first.

The released values are:

- 59.88% for entire-channel holdout over 1,336,632 pairs;
- 59.63% for rolling chronology over 848,957 pairs.

A coin-flip ordering gets 50%. These results clear the 58% release threshold,
but they are far from certainty.

### Calibration

The continuous prediction is converted into three class probabilities using
the empirical distribution of out-of-fold residuals.

The model passes calibration because:

- its multiclass Brier score is lower than the baseline’s in both regimes;
- expected calibration error is below the predeclared `0.10` ceiling.

ECE of `0.0093` and `0.0171` means the aggregate confidence-to-accuracy gap is
small on the retrospective evaluation. It does not guarantee that every
individual probability is accurate.

The chronological calibration row count is smaller because the first rolling
test block has no earlier out-of-fold residuals from which to build a
leakage-safe calibrator.

## Ablation results

The experiment compared six feature sets on identical folds.

| Ablation | Features | Channel-holdout mean fold MAE | Chronological mean fold MAE |
|---|---:|---:|---:|
| Channel history and age | 3 | 0.8279 | 0.8089 |
| Channel, duration, category, title/topic | 529 | 0.8576 | 0.8277 |
| Baseline plus rubric | 537 | 0.8581 | 0.8278 |
| Baseline plus frozen embeddings and interactions | 1,553 | 0.8980 | 0.8703 |
| Full multimodal | 1,585 | 0.8995 | 0.8718 |
| **Adaptive history plus relative thumbnail** | **59** | **0.8050** | **0.7852** |

The released model had the best mean error and satisfied the one-standard-error
selection rule.

Three findings matter:

1. **Absolute visual complexity did not transfer.** Frozen image embeddings,
   interactions, and the full multimodal matrix made performance worse.
2. **The rubric did not improve prediction.** Adding the provisional rubric to
   the declared baseline changed primary mean MAE from `0.8576` to `0.8581`.
3. **Relative context worked better than absolute style.** The selected model
   uses deviations from the channel’s previous 20 thumbnail measurements,
   together with earlier performance and baseline history.

The ablation means are unweighted averages of five fold MAEs. The headline
evaluation aggregates the exact paired evaluation rows, so the chronological
values differ slightly.

## The selected model

The prediction is a fixed blend:

```text
50% strongly regularized history Ridge
+
50% low-capacity LightGBM Huber
```

The Ridge component uses only age, expected baseline views, and history
coverage.

The adaptive component uses:

- those three history measurements;
- duration;
- 18 summaries of earlier relative-performance outcomes;
- 30 current-minus-prior thumbnail measurement deltas;
- 7 summaries of how unusual the thumbnail is for that channel.

This distinction matters: V4.1 is not evidence that a JPEG alone predicts
performance at 59.88%. Channel history and prior outcomes are central inputs.

## Negative controls

The study deliberately breaks thumbnail correspondence and requires the
incremental gain to disappear.

Negative values below mean the corrupted model did not improve on its matched
reference.

| Regime | Control | Incremental MAE gain | 95% interval | Result |
|---|---|---:|---:|---|
| Channel holdout | Shuffled relative thumbnails | -0.025% | [-0.055%, +0.006%] | Pass |
| Channel holdout | Mismatched title and image | -0.055% | [-0.091%, -0.019%] | Pass |
| Chronological | Shuffled relative thumbnails | -0.087% | [-0.131%, -0.040%] | Pass |
| Chronological | Mismatched title and image | -0.100% | [-0.159%, -0.041%] | Pass |

These controls show that corrupted correspondence is not a shortcut to better
evaluation performance. They do not establish a large causal effect from the
thumbnail alone.

## Release-gate results

| Gate | Required | Channel holdout | Chronological |
|---|---|---|---|
| Regression | ≥5% MAE improvement and paired interval excludes zero | Pass, 6.13% | Pass, 5.10% |
| Ranking | ≥58%, ≥2-point gain, both lower bounds above their nulls | Pass | Pass |
| Calibration | Brier beats baseline, ECE ≤0.10 | Pass | Pass |
| Controls | Shuffling and mismatch remove incremental gain | Pass | Pass |

One nuance is worth preserving: the chronological MAE point estimate clears the
5% threshold by only `0.10` percentage points, and its interval includes values
below 5%. The gate requires the point estimate to clear 5% and the interval to
exclude zero; it does not require the full interval to clear 5%.

## What the evidence supports

The released evidence supports saying:

- V4.1 reduces log-ratio MAE by 6.13% against the declared baseline when entire
  channels are held out.
- It reduces MAE by 5.10% in rolling chronological evaluation.
- It orders about 60% of same-channel pairs correctly.
- The continuous output can be converted into empirically calibrated class
  probabilities.
- The result passed the same regression, ranking, calibration, and corruption
  controls in both regimes.
- Prediction is available only when the published bundle and live context
  satisfy the runtime contract.

## What the evidence does not support

Do not describe V4.1 as:

- “60% CTR accuracy”;
- a virality predictor;
- a guarantee of views;
- a causal estimate of changing a thumbnail;
- an image-only model;
- proof that a high rubric score produces higher performance;
- equally reliable for every creator or topic;
- a replacement for YouTube’s own A/B testing.

## Important methodological notes

### The declared baseline is not the strongest simple ablation

The release gate compares V4.1 with the predeclared 529-feature
channel-duration-category-title baseline.

The three-feature history-and-age ablation performed better than that declared
baseline:

| Comparison | Channel holdout | Chronological |
|---|---:|---:|
| History-and-age MAE | 0.8279 | 0.8089 |
| V4.1 MAE | 0.8050 | 0.7852 |
| Approximate reduction | 2.76% | 2.93% |

V4.1 still has the lowest tested error, but the headline 6.13% and 5.10%
improvements are relative to the declared baseline, not the best simple
non-adaptive ablation.

### Pairwise points and intervals use different channel weighting

The headline pairwise point estimate weights every video pair. The stored
candidate interval resamples equal-weight per-channel accuracies.

Likewise, the headline improvement is pair-weighted while its interval is based
on channel-level improvement values. The interval is therefore a separate
channel-robustness check, not a conventional interval around the pair-weighted
point estimate.

A future evaluation should report matching point estimates and intervals for
both pair-weighted and channel-macro estimands.

### The MAE bootstrap resamples rows

The paired MAE bootstrap uses out-of-fold row errors. It does not cluster the
resampling by channel. The underlying primary predictions are channel-held-out,
but a hierarchical or channel-clustered MAE interval would better reflect
within-channel dependence.

### Thumbnail-only incremental value is not isolated

The selected model’s total gain includes prior-performance history, duration,
and relative thumbnail features. The controls ensure corrupted image
correspondence does not help, but the release artifact does not publish a
standalone effect size for correctly matched thumbnail features over the
otherwise identical adaptive nonvisual model.

The correct product claim is therefore about the **released contextual
system**, not about pixels alone.

## V4.1 compared with V3

V3 and V4.1 should not be compared as if they were two models on one unchanged
test.

| Aspect | V3 | V4.1 |
|---|---|---|
| Target | Binary within-channel age-adjusted median split | Continuous strictly historical log view ratio |
| Thumbnail representation | Absolute image and title features | Earlier channel-relative measurements |
| Context | No prior-outcome adaptive block | Channel baseline and earlier outcomes |
| Main validation | Entire channels held out | Channel holdout plus rolling chronology |
| Primary headline | Macro channel AUC `0.5486` | MAE improvement and pairwise accuracy |
| Pairwise result | `0.5456` | `0.5988` holdout, `0.5963` chronological |
| Release | Diagnostic only | Predictive, subject to context and bundle verification |

V4.1 is a better evaluation design and a more useful released system. The
higher pairwise value is not a clean measurement of “how much better the
thumbnail model became,” because the target and context changed.

## Runtime performance boundaries

Even with a released artifact, prediction fails closed unless:

- both sealed evaluation regimes remain passed;
- the release descriptor says the output is available;
- the bundle exists inside the project;
- schema, model version, and SHA-256 checksum match;
- all three history features are present;
- at least 90% of the released feature schema is present.

If those checks fail, the app retains measurements and rubric results but
removes lift, probability, and performance ordering.

## Recommended next performance tests

1. Run a truly prospective evaluation on videos published after the frozen
   study date.
2. Report channel-macro and pair-weighted ranking estimates with matched
   confidence intervals.
3. Use a channel-clustered bootstrap for regression improvement.
4. Publish the correctly matched adaptive model’s incremental value over its
   matched nonvisual version.
5. Evaluate reliability by channel size, category, history depth, and thumbnail
   variation with multiple-testing controls.
6. Replace public views with owner CTR, impressions, or randomized thumbnail
   A/B-test outcomes when available.

## Related documents

- [`training_method.md`](training_method.md) — complete target, feature,
  training, selection, and release procedure
- [`rubrics.md`](rubrics.md) — exact provisional design-rubric contract
- [`best_practices.md`](best_practices.md) — how to use the evidence responsibly
- [`thumbnail-signal-spec-v4.md`](../../../thumbnail-signal-spec-v4.md) — formal V4
  product and release contract
- [`web/src/app/method/page.tsx`](../../../web/src/app/method/page.tsx) — artifact-backed
  methodology presented in the application
