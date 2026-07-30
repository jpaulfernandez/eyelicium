# V4 Best Practices

> **Archived.** This guide belongs to the V4 performance-prediction era. Use
> `../../../README.md` and `../../../FAQ.md` for the current project.

This guide explains how to use Thumbnail Signal V4.1 responsibly and how to
maintain its evidence contract.

It combines two audiences:

1. creators, editors, and designers reviewing thumbnails;
2. maintainers and researchers changing the measurement or model pipeline.

## The golden rule

> Use each output only for the question it was built to answer.

| Output | Use it for | Do not use it for |
|---|---|---|
| Rubric | Structured design review | Predicting views or CTR |
| Channel percentile | Understanding what is unusual for this creator | Claiming a trait caused performance |
| Niche band | Comparing with a versioned category reference | Calling something an industry standard |
| Relative lift | Contextual 14-day public-view estimate | Guaranteed or causal lift |
| Class probability | Uncertainty across underperform/neutral/outperform bands | “Accuracy” for one thumbnail |
| Performance ranking | Directional ordering of shared-context candidates | Automatic publishing decisions |

## Best-practice review workflow

### 1. Start with real context

Provide:

- the actual channel handle or ID;
- the intended shared title;
- the best matching niche, if the automatic choice is wrong;
- two or three realistic candidate thumbnails.

The released model is contextual. It is not designed to evaluate a detached
image with no channel history.

Prediction needs:

- at least 20 earlier eligible long-form uploads;
- complete expected-baseline history features;
- at least 90% coverage of the released feature schema;
- a verified release and inference bundle.

If that context is unavailable, continue with the rubric and visual
measurements rather than inventing a prediction.

### 2. Compare candidates under one shared question

Use the same:

- title;
- channel;
- niche;
- prediction horizon;
- measured dimensions.

The V4 ranking API intentionally accepts one shared title and context for every
candidate. Changing both the image and title makes it difficult to tell which
decision produced the difference.

When designing an experiment, vary one main idea at a time:

- focal subject;
- text treatment;
- emotional moment;
- background contrast;
- composition;
- visual premise.

Micro-adjustments can be tested later, after the stronger concept is selected.

### 3. Inspect the thumbnail at feed size

Always look at the 120-pixel preview before reading the score.

Ask:

- Can the main subject be recognized immediately?
- Can the visible words be read without zooming?
- Does the visual premise survive the reduction?
- Do important details collapse into noise?
- Is the image understandable before the title is read?

The feed-size view is often more decision-relevant than the full-resolution
canvas.

### 4. Keep essential content out of predictable obstructions

Thumbnail Signal exposes normalized overlays for:

- a conservative content safe zone;
- YouTube’s duration-badge area;
- detected text and face boxes;
- the dominant focal region;
- a compact saliency grid.

The product-defined content inset is:

```text
x: 4%
y: 5%
width: 92%
height: 87%
```

The modeled duration-badge region occupies approximately:

```text
rightmost 22%
bottommost 18%
```

Treat these as conservative review guides, not an official guarantee that
YouTube will render every surface identically.

Do not place a critical word, price, facial expression, or visual reveal under
the bottom-right badge region.

### 5. Use text intentionally

V4 does not require on-image text. No-text candidates receive full credit for
text-specific rubric checks.

If text is present:

- keep it readable at feed size;
- use a short treatment when possible;
- avoid repeating the title word for word;
- check the duration-badge collision overlay;
- verify OCR recognized what a person is expected to read.

The rubric gives full raw word-count fit to one through five recognized words
and tapers after that. This is a research-informed review preference, not a
proven performance law.

Do not add text merely to increase a score.

### 6. Make the title and thumbnail complementary

The title and thumbnail should communicate one coherent promise while carrying
different information.

A practical test:

1. read only the title;
2. inspect only the thumbnail;
3. combine them;
4. ask whether the combined meaning is clearer or merely duplicated.

The rubric measures semantic alignment and OCR non-duplication. High alignment
with complete duplication is not the goal.

### 7. Prefer a concrete hook to generic decoration

The V4 hook prompts favor a visible question, consequence, transformation,
contrast, reveal, obstacle, or decisive moment.

Examples:

- tech: show the surprising consequence, not only the product;
- education: show the puzzle or transformation, not a generic classroom;
- gaming: show the decisive moment, not an unedited screenshot;
- finance: show the concrete risk or reversal, not a generic cash collage;
- travel: show the obstacle or unusual place, not only a postcard view.

These are prompt-based review cues, not causal performance claims.

### 8. Balance recognition with variation

Channel fit has value because returning viewers should recognize the creator’s
visual language. Exact repetition can also remove useful differences between
candidates.

The V3 diagnostic found stronger model separation on channels whose thumbnails
actually varied:

```text
low variation:  0.5353 macro AUC
high variation: 0.5642 macro AUC
difference:    +0.0288
```

This was associational, not causal. The practical lesson is simply:

- preserve recognizable channel cues;
- make the new video’s premise visibly distinct;
- avoid both a locked template and an unrelated visual identity.

### 9. Treat hierarchy, separation, and clutter as review questions

Common design advice favors:

- one clear focal structure;
- strong foreground/background separation;
- controlled clutter.

Most corresponding V3 within-channel public-view associations ran in the
opposite direction. That does not prove the advice wrong for cold-feed clicks,
but it means these criteria should not be optimized blindly.

Use them as questions:

- Is the intended subject clear?
- Is the supporting complexity useful?
- Is visual density communicating substance or creating confusion?
- Does separation survive at feed size?

Do not chase a minimal or maximally separated look solely because the rubric
awards a higher signed percentile.

### 10. Diagnose the criterion, not only the total

The overall rubric score compresses seven different review questions. Before
changing a design:

1. open the criterion detail;
2. inspect the raw measurements;
3. confirm score coverage;
4. read the research direction;
5. check whether the corpus agreed or disagreed;
6. look at the channel or niche reference used for the band.

Prefer a clear, intentional improvement to one weak criterion over general
“score optimization.”

### 11. Compare only like-for-like rubric evidence

Rubric ranking is valid only when every candidate:

- reaches at least 80% rubric coverage;
- has an overall score;
- uses the identical set of available dimensions.

If one candidate has semantic or OCR evidence and another does not, fix the
measurement problem or review the criterion details manually. Do not rank
incomparable totals.

### 12. Keep rubric order and performance order separate

The compare page can show:

- rubric ordering;
- a criterion-difference heatmap;
- empirical performance ordering.

These may disagree. That is not an application error.

The rubric encodes a design framework. The empirical model estimates relative
public-view performance from channel history, prior outcomes, duration, and
relative thumbnail measurements.

If the two orders differ, inspect why instead of silently choosing one as the
truth.

### 13. Read a prediction as evidence, not a command

V4.1’s pairwise accuracy is about 60% in both evaluation regimes.

For every ten comparable same-channel pairs:

- roughly six are ordered correctly;
- roughly four are not.

Use the ranking as one input alongside:

- editorial intent;
- factual accuracy;
- audience knowledge;
- brand constraints;
- accessibility;
- the magnitude and stability of the candidate differences.

Do not auto-publish the top-ranked candidate without human review.

### 14. Validate after publication

Public-view prediction is a proxy. The strongest next evidence is:

- YouTube Test & Compare;
- owner impressions and CTR;
- prospective performance on new uploads;
- a preplanned sequence of controlled thumbnail tests.

Record:

- the exact image and title;
- publication and replacement times;
- impressions and CTR windows;
- traffic-source mix;
- whether YouTube changed the thumbnail allocation;
- the channel context available at decision time.

Do not use final lifetime views as if they isolated a thumbnail change.

## A practical candidate checklist

Before analysis:

- [ ] The channel identifier resolves correctly.
- [ ] The shared title is the intended publication title.
- [ ] The niche is correct.
- [ ] Every candidate uses the same aspect ratio and realistic export quality.
- [ ] Candidates represent meaningful alternatives, not accidental file
      variants.

During visual review:

- [ ] The premise remains understandable at 120 pixels.
- [ ] Essential content stays out of the duration-badge area.
- [ ] Text is readable and OCR recognized it correctly.
- [ ] The title and image add complementary information.
- [ ] The focal subject and supporting detail are intentional.
- [ ] Channel recognition and candidate novelty are balanced.

Before deciding:

- [ ] Rubric coverage is at least 80%.
- [ ] Candidate rubric dimensions match.
- [ ] Corpus disagreement has been read where relevant.
- [ ] Prediction availability and feature coverage are visible.
- [ ] The ~60% pairwise ceiling is understood.
- [ ] A post-publication validation plan exists.

## Common mistakes

| Mistake | Better practice |
|---|---|
| Calling the rubric a performance score | Name it a provisional design rubric |
| Reading 80/100 as an 80% chance | Read it as a weighted signed-percentile score |
| Calling 59.88% “CTR accuracy” | Say same-channel pairwise ordering on public-view residuals |
| Comparing candidates with different titles | Use one shared title and context |
| Optimizing every criterion upward | Inspect caveats and corpus disagreement |
| Adding text because the rubric measures it | Use text only when it improves communication |
| Treating a “strong” band as universal quality | Name the channel or niche quartile reference |
| Ignoring unavailable dimensions | Fix coverage or withhold the comparison |
| Treating predicted lift as guaranteed | Use it as a bounded contextual estimate |
| Skipping real-world tests | Validate with future uploads or A/B data |

## Best practices for maintainers and researchers

### 1. Version the question, not only the model

Keep the target formula, eligibility, history window, class thresholds, and
evaluation timestamp in versioned configuration.

A model version is not reproducible if the label silently changes underneath
it.

### 2. Preserve strict chronology

- Current outcomes must not enter their own baseline.
- Future uploads must not enter historical context.
- Simultaneous timestamps must stay on the same side of a split.
- Rolling folds must train only on earlier same-channel rows.

Retain the chronology audits as hard failures.

### 3. Use identical folds for every ablation

Feature-set comparisons are meaningful only when evaluated on the same rows and
fold boundaries.

Store matrix hashes and fold-level metrics with the release.

### 4. Compare against more than one baseline

Keep the predeclared release baseline, but also report:

- the simplest history-only model;
- the strongest nonvisual matched model;
- the selected model;
- the corrupted-image controls.

This prevents a weak declared baseline from making an incremental gain look
larger than it is.

### 5. Match points and confidence intervals

If a metric is pair-weighted, report a pair-weighted interval. If it is
channel-macro, report a channel-macro point and interval.

For MAE, prefer channel-clustered or hierarchical resampling when channels
contain many correlated rows.

### 6. Keep the rubric out of empirical output fields

Rubric scores may be model ablation inputs, but they must never populate:

- relative lift;
- class probabilities;
- empirical winner labels;
- release-gate status.

The current ablation found that adding rubric scores did not improve MAE.

### 7. Freeze external models and references

- Pin the exact CLIP revision.
- Record model and artifact hashes.
- Refuse silent downloads in ordinary runtime.
- Mark OCR or semantic dimensions unavailable instead of substituting values.
- Rebuild reference artifacts intentionally and reseal affected evidence.

### 8. Package model data defensively

Prefer data-only artifacts over executable serialization.

The current release stores:

- Ridge coefficients and scaler arrays;
- LightGBM’s text representation;
- sorted calibration residuals;
- exact feature names;
- model version and matrix hashes.

Runtime must verify path, schema, version, checksum, feature alignment, finite
values, and coverage before inference.

### 9. Fail closed without collapsing the product

If a gate, bundle, or request fails:

- remove lift, probability, and performance ranking;
- preserve rubric, overlays, and descriptive channel context;
- return a stable reason;
- never insert placeholder numbers.

### 10. Keep provenance beside the result

Expose:

- model and rubric version;
- release artifact;
- score and feature coverage;
- reference basis;
- measured inputs and formulas;
- confidence intervals and gate reasons;
- public-view and causal limitations.

### 11. Test the product states, not only functions

Maintain tests for:

- diagnostic and predictive modes;
- two- and three-candidate comparison;
- missing bundle and checksum mismatch;
- insufficient history and feature coverage;
- mobile layout;
- keyboard access;
- chart table alternatives;
- serious and critical accessibility violations.

### 12. Never move a threshold after seeing the result

If a gate changes, create a new version with a written rationale. Do not reseal
an old result under a more convenient rule.

## Related documents

- [`training_method.md`](training_method.md) — how V4.1 was trained and released
- [`model_performance.md`](model_performance.md) — metrics, gates, caveats, and
  claim boundaries
- [`rubrics.md`](rubrics.md) — exact rubric formulas and scoring rules
- [`PRODUCT.md`](../../../PRODUCT.md) — product purpose and evidence-layer contract
- [`DESIGN.md`](../../../DESIGN.md) — interface, accessibility, and visual-system rules
