# Our V4 Design Rubric

> **Archived.** This explains the V4 rubric. The active framework is defined by
> `../../../config/v5/rubric.yaml` and `../../../v5.md`.

Thumbnail Signal V4 uses a deterministic seven-criterion rubric to review
long-form YouTube thumbnails.

Its formal label is:

> **Provisional research-informed design score**

The rubric is useful for structured review. It is **not** a validated industry
standard, a causal formula, a CTR score, or the V4.1 empirical performance
model.

## Keep the three evidence layers separate

| Layer | Question it answers | Can it predict performance? |
|---|---|---|
| Design rubric | How does the candidate align with the declared design framework? | No |
| Channel and niche context | Where do its measured traits sit relative to reference thumbnails? | Descriptive only |
| Empirical model | What relative outcome does the released contextual model estimate? | Yes, when gates and runtime coverage pass |

A candidate can have a high rubric score and a weak empirical prediction, or
the reverse. The application keeps those outputs in separate namespaces for
that reason.

## Rubric version and reference corpus

| Item | Value |
|---|---|
| Rubric version | `4.0.0` |
| Active product release | V4.1 |
| Reference thumbnails | 42,488 |
| Structural measurements | 24 |
| Frozen semantic measurements | 4 |
| OCR measurements | 2 |
| Supported niches | 13, including general |
| Minimum overall-score coverage | 80% |

The reference builders record `view_labels_used: false`. Corpus percentiles are
measurement references, not performance-trained rubric weights.

## The seven criteria

| Criterion | Weight | Purpose |
|---|---:|---|
| Small-screen readability | 20% | Does the design remain readable and unobstructed at feed size? |
| Visual hierarchy | 15% | Is attention organized around a clear visual structure? |
| Subject separation | 15% | Does the foreground distinguish itself from its background? |
| Controlled clutter | 15% | Is visual density kept within the declared clarity preference? |
| Title-thumbnail complementarity | 20% | Does the image support the title without merely repeating it? |
| Emotional or visual hook | 10% | Does the image express a specific, memorable event or contrast? |
| Channel or niche fit | 5% | Does the candidate remain legible within its creator and category context? |

The weights sum to 100%. They are configuration values, not learned model
coefficients.

## How a raw measurement becomes a rubric score

### 1. Measure the image

The system extracts reproducible raw values from:

- structural computer vision;
- frozen CLIP semantic similarity;
- Tesseract OCR;
- recent channel embeddings when available.

### 2. Place each value in a frozen reference distribution

Each raw value becomes a mid-rank percentile from 0 to 100.

If the declared research direction is `higher`, a high raw value produces a
high rubric percentile. If the direction is `lower`, the percentile is
inverted.

For example:

```text
raw value is at the 80th corpus percentile

higher-is-preferred → rubric percentile 80
lower-is-preferred  → rubric percentile 20
```

This is a **research-signed percentile**, not a raw channel percentile and not
the probability of success.

### 3. Combine subfeatures inside a criterion

Most subfeatures receive equal weight.

Two criteria have explicit internal weights:

- title-thumbnail complementarity: 70% CLIP alignment, 30% OCR non-duplication;
- channel or niche fit: 50% recent-channel similarity, 50% niche similarity.

If a measurement is unavailable, it does not receive a substitute value. The
criterion is normalized over its available subfeature weight and reports its
coverage.

### 4. Apply the seven declared criterion weights

The overall score is the weighted mean of available criterion evidence,
normalized by its measured coverage.

The overall score is withheld when less than 80% of the declared weight is
measured.

### 5. Add a contextual band

The numeric rubric score and the contextual band are separate.

Bands use:

1. recent-channel rubric quartiles when available;
2. selected-niche quartiles as fallback;
3. `unavailable` when neither reference exists.

| Band | Rule |
|---|---|
| `needs_attention` | Score below the first quartile |
| `mixed` | Score from the first quartile up to, but not including, the third |
| `strong` | Score at or above the third quartile |

A “strong” band therefore means strong relative to the named channel or niche
reference. It does not mean predicted to outperform.

## Criterion 1 — Small-screen readability

**Weight:** 20%

```text
equal mean of:
  legibility_ssim_120            higher
  legibility_edge_retention      higher
  textd_max_height_frac          higher
  textd_badge_collision          lower
  ocr_word_count_fit             higher
```

### What it measures

- how much structure survives a 120-pixel feed-size rendering;
- how much edge information remains visible;
- whether detected text is large enough to read;
- whether text collides with YouTube’s duration-badge area;
- whether recognized text stays within the rubric’s short-text preference.

### Text handling

If no on-image text is detected, text-specific checks receive full credit. The
rubric does not require adding text merely to earn points.

If text is present:

- one through five recognized words receive full raw word-count fit;
- longer treatments taper to zero at twelve words;
- the score still depends on the frozen corpus percentile.

### Evidence caveat

In the V3 within-channel public-view study:

- larger detected text agreed with the declared direction;
- structural survival and edge retention ran in the opposite direction;
- badge collision weakly ran in the opposite direction;
- OCR word-count fit was not tested there.

This criterion remains research-informed, not empirically validated by the
performance study.

## Criterion 2 — Visual hierarchy

**Weight:** 15%

```text
equal mean of:
  sal_gini                        higher
  sal_top_blob_frac               higher
  sal_second_blob_ratio           lower
  sal_centroid_thirds_affinity    higher
```

### What it measures

- concentration of saliency;
- dominance of the largest focal region;
- whether a second region competes with the primary region;
- proximity of the saliency center to a rule-of-thirds intersection.

### Evidence caveat

All four measured directions disagreed with the V3 within-channel public-view
association. Busier and less focally concentrated thumbnails performed
slightly better in that narrower dataset.

That does not prove visual hierarchy is bad for cold-feed clicks. It means this
criterion must remain a review hypothesis rather than a performance claim.

## Criterion 3 — Subject separation

**Weight:** 15%

```text
equal mean of:
  fg_delta_e76                    higher
  fg_delta_lightness              higher
  fg_delta_chroma                 higher
  fg_boundary_concentration       higher
```

### What it measures

- total foreground/background color distance;
- lightness difference;
- chroma difference;
- concentration of contrast around the estimated foreground boundary.

### Evidence caveat

Only chroma difference agreed with the research direction in the V3
association table, and its univariate effect was near chance. The other three
ran in the opposite direction.

Use this criterion to inspect separation, not to claim that increasing
separation will cause more views.

## Criterion 4 — Controlled clutter

**Weight:** 15%

```text
equal mean of:
  clutter_jpeg_density    lower
  clutter_region_count    lower
  sal_blob_count          lower
  sal_coverage            lower
```

### What it measures

- image complexity through JPEG density;
- number of distinct visual regions;
- count of salient regions;
- share of the frame occupied by saliency.

### Evidence caveat

Saliency coverage agreed weakly with the declared lower-is-preferred direction.
JPEG density, region count, and saliency-blob count ran in the opposite
direction in the V3 within-channel study.

The rubric therefore treats controlled clutter as a design framework, while
the product also exposes corpus disagreement beside the criterion.

## Criterion 5 — Title-thumbnail complementarity

**Weight:** 20%

```text
0.70 × percentile(CLIP image-title alignment)
+
0.30 × percentile(OCR title non-duplication)
```

### What it measures

- whether the frozen image embedding semantically aligns with the supplied
  title;
- whether recognized thumbnail words add information instead of duplicating
  the title word for word.

OCR non-duplication is:

```text
1 - overlap(recognized thumbnail tokens, title tokens)
```

If there is no on-image text, non-duplication receives full credit.

### Evidence caveat

This criterion has not been validated as a causal or predictive performance
score. CLIP alignment is semantic similarity, not human comprehension, and OCR
can miss stylized or multilingual text.

## Criterion 6 — Emotional or visual hook

**Weight:** 10%

```text
percentile(
  mean image similarity to positive niche prompts
  -
  mean image similarity to negative niche prompts
)
```

Examples of positive prompt themes include:

- a surprising consequence or before-and-after contrast in tech;
- a decisive moment or challenge in gaming;
- a clear puzzle or transformation in education;
- a reveal, conflict, obstacle, or concrete outcome in other niches.

The prompts are versioned in
[`config/v4/hook-prompts.yaml`](../../../config/v4/hook-prompts.yaml).

### Evidence caveat

This measures proximity to a fixed prompt framework. It is not a human emotion
detector, novelty score, or learned guarantee of clicks.

## Criterion 7 — Channel or niche fit

**Weight:** 5%

```text
0.50 × percentile(similarity to recent channel thumbnails)
+
0.50 × percentile(similarity to selected niche prompts)
```

### What it measures

- semantic continuity with the channel’s recent visual language;
- semantic fit with the selected niche description.

This criterion has the smallest declared weight because fit and novelty can
pull in opposite directions. A candidate can be recognizable without copying a
locked template.

### Evidence caveat

Similarity does not establish that a design is original, on-brand, or likely to
win. Channel fit is also unavailable when recent channel embeddings cannot be
measured.

## Research direction versus corpus direction

The rubric intentionally preserves the declared research direction while also
reporting whether the V3 corpus association agreed.

| Criterion | Agreed subfeatures | Disagreed subfeatures | Not tested |
|---|---:|---:|---:|
| Small-screen readability | 1 | 3 | 1 |
| Visual hierarchy | 0 | 4 | 0 |
| Subject separation | 1 | 3 | 0 |
| Controlled clutter | 1 | 3 | 0 |
| Title-thumbnail complementarity | 0 | 0 | 2 |
| Emotional or visual hook | 0 | 0 | 1 |
| Channel or niche fit | 0 | 0 | 2 |

The disagreement is not hidden because the two evidence sources answer
different questions:

- the design framework is primarily about cold-feed attention and
  comprehensibility;
- the V3 corpus measured weak, univariate associations with age-adjusted public
  views within the same creator.

Neither source establishes causal thumbnail lift.

## Special scoring rules

### No detected text

Text-specific subfeatures receive full credit. No-text thumbnails are not
penalized for lacking text height, word count, badge avoidance, or title
non-duplication.

### Missing semantic model

If the pinned CLIP model is unavailable, semantic dimensions are marked
unavailable. The system does not insert neutral or random values.

### Missing OCR

If Tesseract is unavailable or fails, OCR dimensions are withheld with a
reason. Text detector boxes are not substituted for recognized words.

### Face detection

Faces are measured and can be shown in overlays, but face presence is not a
rubric criterion and is never an automatic positive.

### Safe zone and overlays

The app exposes focal regions, text boxes, face boxes, a conservative content
safe zone, the duration-badge region, and a saliency grid. Most of these are
diagnostic overlays, not additional hidden score inputs.

## Comparing candidates by rubric

Rubric ordering is available only when:

- there are two or three candidates;
- every candidate has an overall score;
- every candidate meets the 80% coverage threshold;
- every candidate was measured on the identical set of dimensions.

If one candidate lacks CLIP or OCR evidence that another candidate has, the
rubric refuses to rank them.

The comparison also returns a criterion-difference heatmap so a reviewer can
see *why* scores differ instead of relying only on the overall number.

Rubric order and empirical performance order remain separate.

## How to describe the rubric

Preferred language:

- “research-informed design rubric”;
- “signed corpus percentile”;
- “strong relative to this channel’s quartiles”;
- “the corpus association disagreed with this research direction”;
- “measurement unavailable”;
- “provisional review criterion.”

Avoid:

- “viral score”;
- “CTR score”;
- “industry-standard grade”;
- “this change will increase views”;
- “the model says this design is good”;
- “faces always help”;
- “a score of 80 means an 80% chance of success.”

## Configuration and implementation

- [`config/v4/rubric.yaml`](../../../config/v4/rubric.yaml) — exact dimensions, weights,
  directions, formulas, sources, and reference artifacts
- [`config/v4/hook-prompts.yaml`](../../../config/v4/hook-prompts.yaml) — frozen CLIP
  revision and niche prompts
- [`src/thumbnail_signal/v4/rubric.py`](../../../src/thumbnail_signal/v4/rubric.py) —
  deterministic percentile, coverage, criterion, overall-score, and band logic
- [`src/thumbnail_signal/v4/semantics.py`](../../../src/thumbnail_signal/v4/semantics.py)
  — frozen semantic measurements
- [`src/thumbnail_signal/v4/ocr.py`](../../../src/thumbnail_signal/v4/ocr.py) — OCR
  normalization, word-count fit, and title non-duplication
- [`artifacts/v4/niche-rubric-reference.json`](../../../artifacts/v4/niche-rubric-reference.json)
  — versioned general and niche quartiles
- [`docs/research-framework-replication.md`](../../research-framework-replication.md)
  — corpus agreements, disagreements, and the governing caveat
