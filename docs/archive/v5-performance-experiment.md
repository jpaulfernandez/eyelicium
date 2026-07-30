# Thumbnail Signal V5 Performance Experiment (Archived)

## Status

**Proposed specification. Not yet released.**

V5 is a category-aware thumbnail review experience built on the preserved V4.1
measurement and machine-learning evidence. V4.1 remains the active predictive
release until every V5 artifact, evaluation gate, API contract, and interface
test described here passes.

V5 changes the product surface more than the scientific boundary. A creator can
upload a thumbnail, enter the proposed title, select a category, and receive a
plain-language visual review immediately. Adding a channel is optional and
unlocks a more personalized comparison and, when the empirical model has enough
context, a performance estimate.

The product must never present a design-framework result as a CTR prediction or
a promise of views.

## Product promise

V5 answers three different questions:

1. **Framework match:** How well does this thumbnail align with the
   research-informed checks we can measure?
2. **Category context:** How does the thumbnail compare with the reference
   range for its selected category?
3. **Performance context:** When channel history is available, what relative
   outcome does the released empirical model estimate?

These answers must remain visually and semantically separate.

The primary user-facing promise is:

> Review your thumbnail before you publish. See what already works, what may
> need attention, and how the design compares with thumbnails in your category.

The supporting caveat is:

> This is a research-informed design review. It does not guarantee clicks,
> views, or video performance.

## What “good” means in V5

V5 does not claim to know whether a thumbnail is universally good.

When the interface says **Strong match**, it means:

- enough measurements were available to complete the review;
- its weighted framework result landed in the stronger range of the named
  category or channel reference;
- the supporting evidence and reference version are available to inspect.

It does not mean:

- the thumbnail will receive a high CTR;
- the video will receive more views;
- the thumbnail caused the observed patterns in the research corpus;
- the design is better for every audience, topic, creator, or traffic source.

V5 uses the following user-facing states instead of a universal pass or fail:

| Internal band | User-facing label | Meaning |
|---|---|---|
| `strong` | **Strong match** | The candidate sits in the stronger framework range for the named reference. |
| `mixed` | **Mixed match** | Some checks are strong and others may need review. |
| `needs_attention` | **Needs review** | Several checks sit outside the stronger framework range. |
| `unavailable` | **Review incomplete** | The system could not complete enough checks for a fair summary. |

“Needs review” is preferred over “failed.” The framework is provisional, so the
product must not imply that a thumbnail failed an objective industry standard.

### State calculation

The result state is deterministic and auditable:

1. If measured framework coverage is below 80%, return **Review incomplete**.
2. Select the recent-channel reference when enough channel evidence exists.
3. Otherwise select the confirmed category reference.
4. If the category reference is under-supported, use the general reference and
   disclose the fallback.
5. Let `Q1` and `Q3` be the first and third quartiles of the selected reference.

| Rule | Result state |
|---|---|
| Overall score at or above `Q3` | **Strong match** |
| Overall score from `Q1` up to, but not including, `Q3` | **Mixed match** |
| Overall score below `Q1` | **Needs review** |

This state describes framework position within the named reference. It is not
derived from the model’s performance probabilities.

## Research and evidence foundation

### What we studied

The V5 explanation may say:

> We started with published research and practitioner evidence about visual
> attention, feed-size readability, subject separation, clutter, visible text,
> and the relationship between a title and its thumbnail. We then turned those
> ideas into measurements and tested them on real YouTube thumbnails.

The current versioned corpus contains:

- 42,488 measured thumbnails;
- 28,306 videos with strict, history-based performance targets;
- 390 channels in the released V4.1 empirical study;
- 13 category references, including the general fallback.

These values must be loaded from versioned artifacts. They must not be copied
into the interface as permanent hardcoded marketing numbers.

### What “top-performing” means

V5 must not label a thumbnail as good merely because it came from a large or
famous channel.

For research and model training, a stronger-performing video is defined
relative to the same creator’s earlier eligible uploads:

```text
y = log((views + 1) / (expected channel views + 1))
```

Expected channel views use only strictly earlier eligible uploads from that
channel. This reduces, but does not remove, the effects of channel size and
upload age.

For category analysis:

- the top group contains videos in the stronger range of channel-normalized
  outcomes;
- the comparison group includes typical and weaker outcomes;
- both groups are needed to learn a distinction;
- raw view count alone never determines whether an example is “top”;
- the model is evaluated on channels that were not used to fit it.

The user-facing page may say:

> We studied real creators across multiple categories, including established
> channels and videos that performed above or below each creator’s usual
> result. We compare videos with their own channel history, so a large channel
> is not automatically treated as better.

The product must not say:

- “We trained on the world’s best thumbnails.”
- “Top creators prove these rules work.”
- “We copied the formula used by viral creators.”
- “Every high-performing video had a high framework score.”

Those claims are not supported by the current evidence.

### Research disagreement remains visible

The current corpus does not agree with every direction proposed by the design
literature. Some within-channel higher-performing videos were busier, more
text-heavy, and less focally concentrated than the framework would prefer.

V5 must preserve this disagreement instead of silently rewriting it.

Each criterion may show:

- **Research and corpus agree**
- **Research and corpus differ**
- **Not tested against outcomes**

The short explanation is:

> Research and historical video data do not always answer the same question.
> We show the disagreement so you can use the score as a review tool, not a
> rule that must always be followed.

## Machine-learning contract

### Primary task: regression

V5 remains a supervised machine-learning project.

The primary empirical task is regression over the continuous
channel-normalized performance target:

```text
y = log((views + 1) / (expected channel views + 1))
```

Regression remains primary because it:

- preserves more information than thresholding every example first;
- supports relative-lift estimates;
- supports ranking two or three candidates;
- can be converted into calibrated user-facing classes;
- matches the released V4.1 training and evaluation contract.

### Derived classification

The application may derive three calibrated performance classes from the
regression output:

| Predicted actual-to-expected ratio | Class |
|---|---|
| Below 0.75 | `underperform` |
| 0.75 to 1.25, inclusive | `neutral` |
| Above 1.25 | `outperform` |

These are performance classes, not design-quality grades.

If an academic requirement explicitly requires a trained classifier, V5 may
also train an ordinal logistic or multinomial logistic baseline using the same
folds and labels. That classifier is an experimental comparison. It does not
replace the continuous regression target unless it independently passes its
predeclared gates.

### The rubric is not the training label

The model must not train itself to reproduce the hand-authored rubric score.
Doing so would create circular evidence:

```text
human-written rubric -> generated label -> model learns generated label
```

The external empirical target is channel-normalized historical performance.
The rubric remains an interpretable design-review layer and a possible feature
family, not the definition of success.

## V5 category-aware scorer

### Required quick-review inputs

- one thumbnail image;
- one proposed video title;
- one selected category.

### Optional personalized input

- channel handle, URL, or channel ID.

The category selector contains:

- Technology
- Gaming
- Education
- Vlog
- Entertainment
- News and politics
- Beauty and fashion
- Food and cooking
- Fitness and health
- Travel and lifestyle
- Music and podcasts
- Finance and business
- General or not sure

The product may suggest a category from the title and image, but the creator
must be able to confirm or change it. An inferred category is never silently
treated as user-confirmed.

### Why category is requested

Category changes the comparison, not the laws of image processing.

For example:

- text and visual density may be common in Gaming but unusual in Finance;
- faces may be typical in Vlogs but less common in some Technology formats;
- title repetition may behave differently in News than in Education;
- a familiar visual style may help recognition in one category and feel
  generic in another.

The same raw measurements are taken for every category. V5 changes the
reference ranges and may learn regularized category interactions when the
evaluation supports them.

### Category calibration strategy

V5 must not train 13 unrelated models. Category sample sizes are uneven, and
small independent models would overfit.

V5 keeps two category artifacts separate:

1. The **framework reference** contains category distributions of measured
   rubric results. Its builders do not read performance labels.
2. The **empirical category calibrator** may use channel-normalized performance
   labels. It is part of the gated performance model and never changes a
   framework score at runtime.

The default empirical candidate is one global regularized model with:

- the seven rubric criterion scores;
- underlying structural measurements;
- OCR measurements;
- frozen image-title semantic measurements;
- one-hot category;
- regularized category-by-measurement interactions.

Category-specific empirical calibration then maps the shared prediction into a
category performance distribution. Framework percentiles continue to come from
the separate framework reference. Categories with insufficient evidence shrink
toward the appropriate general reference in either layer.

The minimum row count, minimum channel count, and shrinkage rule must be
versioned configuration values. If a category does not meet those requirements,
the app says:

> We do not yet have enough reference examples for a category-specific result,
> so this review uses the general thumbnail reference.

### What “tuning the rubric” means

V5 uses the phrase carefully. It does not silently rewrite the research
framework until the historical data produces a favorable story.

There are three possible adjustments:

1. **Reference tuning:** Keep the seven criteria and declared directions, but
   compare the resulting measurements with the selected category’s
   distribution. This is the default V5 framework behavior.
2. **Weight testing:** Test whether regularized category-by-criterion
   interactions add stable predictive value for channel-normalized outcomes.
   These learned relationships belong to the empirical model unless a separate
   human-validation study supports promoting them into the design framework.
3. **Direction disagreement:** If historical outcomes point in the opposite
   direction from the research framework, show both findings. Do not flip the
   framework direction without naming the evidence change.

The plain-language explanation may say:

> We tune the category comparison using real thumbnail measurements and test
> whether different patterns are associated with stronger or weaker outcomes.
> When the research framework and historical data disagree, we show that
> difference instead of hiding it.

### Cold-start model

The quick-review flow has no channel history at inference. It therefore needs a
new V5 cold-start experiment using only features available from:

- the uploaded image;
- the proposed title;
- the selected category.

Channel history may be used to construct leakage-safe training labels, but it
cannot appear as an inference feature in the cold-start model.

The cold-start model does not inherit V4.1 accuracy. It must pass a new
evaluation before the quick-review flow can show any empirical performance
probability.

Until that happens, quick review shows:

- framework match;
- category context;
- measured evidence;
- prioritized review suggestions;
- no empirical performance prediction.

### Personalized model

When the creator provides a channel and enough earlier history is available,
V5 may use the released contextual model or a gated successor.

Personalized features may include:

- expected channel baseline;
- earlier relative outcomes;
- current thumbnail differences from the previous 20 measured thumbnails;
- title and duration context;
- channel and category reference coverage.

The personalized prediction must remain in its own evidence section.

## Training dataset

### Eligibility

A video may supply an empirical target only when it:

- has valid public views and publication time;
- is longer than 180 seconds;
- is at least 14 days old at the frozen evaluation date;
- has at least 20 strictly earlier eligible uploads from the same channel.

Future or simultaneous uploads must never enter an earlier video’s baseline or
features.

### Strong, typical, and weak research cohorts

For interpretability, V5 may describe three outcome cohorts after the continuous
target is constructed:

| Cohort | Definition |
|---|---|
| Stronger outcome | Upper category-aware band of channel-normalized performance |
| Typical outcome | Middle band |
| Weaker outcome | Lower category-aware band |

These cohorts are descriptive. Regression continues to train on the continuous
target unless an explicit ablation says otherwise.

### Avoiding “top creator” bias

Training only on large or successful channels would create survivor bias and
would not provide an adequate negative comparison.

V5 must:

- include stronger and weaker videos from the same channels;
- balance or weight categories without duplicating rare examples excessively;
- keep all videos from one channel in the same outer evaluation fold;
- report metrics by category and channel size where the artifacts support it;
- verify that creator identity cannot leak across train and test;
- compare against category-only and history-only baselines.

## Model candidates and baselines

Every V5 experiment runs on identical outer folds.

At minimum, compare:

1. global mean or median prediction;
2. category median prediction;
3. fixed rubric score mapped to the target;
4. title and category regression;
5. image, title, and category cold-start regression;
6. category-interaction cold-start regression;
7. personalized contextual regression when channel history is available.

The interpretable baseline should use regularized Ridge regression.

The higher-capacity candidate may use a constrained LightGBM Huber regressor.
Tree depth, leaf count, minimum child rows, regularization, and random seed must
be frozen before final evaluation.

The one-standard-error rule selects the simplest statistically competitive
candidate.

## Evaluation

### Primary regime: entire channels held out

Five-fold grouped evaluation keeps every channel entirely outside the fold used
to train its prediction.

This asks:

> Does the relationship transfer to creators the model did not fit on?

### Secondary regime: rolling chronology

Five expanding-window folds train on older eligible uploads and evaluate newer
ones.

This asks:

> Does the model still work when it predicts forward through time?

### Required metrics

Regression:

- mean absolute error;
- relative MAE improvement over the declared baseline;
- paired channel-clustered bootstrap interval;
- Spearman correlation;
- within-channel pairwise ordering accuracy.

Derived classes:

- macro F1;
- balanced accuracy;
- multiclass Brier score;
- expected calibration error;
- confusion matrix by category.

Product utility:

- abstention rate;
- measurement coverage;
- percentage of requests using category fallback;
- percentage of personalized requests with sufficient channel history.

### Negative controls

V5 must test:

- image measurements shuffled within category;
- title and image deliberately mismatched;
- category labels shuffled;
- strong and weak cohort labels permuted within channel.

If corrupted inputs retain the same incremental benefit, the corresponding
performance claim fails.

### Release gates

The cold-start and personalized outputs are gated independently.

At minimum:

- regression MAE improves at least 5% over its declared baseline;
- the paired improvement interval excludes zero;
- pairwise accuracy reaches at least 0.58;
- pairwise improvement over baseline reaches at least 0.02;
- calibrated Brier score beats baseline;
- expected calibration error is at most 0.10;
- image, title, and category controls remove their claimed incremental gain;
- both outer evaluation regimes pass;
- per-category results and fallback coverage are published.

A failed cold-start gate does not remove the design rubric or category
benchmark. It only withholds cold-start performance predictions.

## App experience

### Page title and opening copy

Route: `/score`

Page title:

> Check your thumbnail before you publish

Supporting copy:

> Upload your thumbnail, add the title, and choose a category. We will show
> what aligns with our research-informed framework, what may need attention,
> and how the design compares with similar content.

Primary action:

> Review my thumbnail

Privacy note:

> Your image is measured for this review and is not retained.

### Input order

The form follows the creator’s mental model:

1. Upload thumbnail.
2. Enter video title.
3. Choose category.
4. Optionally add a channel for a personalized result.
5. Run review.

The channel input appears under a progressive disclosure:

> Add your channel for a personalized comparison

Its supporting text says:

> Optional. This lets us compare the draft with your recent thumbnails and may
> enable a contextual performance estimate.

### Result hierarchy

The result screen must answer these questions in order:

1. What is the overall framework result?
2. What can I see in the thumbnail at feed size?
3. Which checks are strong and which need review?
4. What should I consider changing first?
5. How does this compare with the selected category?
6. Is a personalized performance estimate available?
7. What evidence produced the result?

### Result layout

Desktop:

```text
┌──────────────────────────────────────────────────────────────────────┐
│ Framework result: Strong match for Education                         │
│ This draft aligns well with the checks we could complete.            │
│ Research-informed design review, not a prediction of CTR or views.   │
├───────────────────────────────┬──────────────────────────────────────┤
│ Uploaded thumbnail            │ Feed-size preview                    │
│ Selectable overlays           │ What remains readable at 120 px      │
├───────────────────────────────┴──────────────────────────────────────┤
│ Your scoring profile                                                 │
│ Readability      [reference range────●your result────strong range]    │
│ Hierarchy        [reference range─●───────────────strong range]       │
│ Subject          [reference range────────●────────strong range]       │
│ Clutter          [reference range──────●──────────strong range]       │
│ Title match      [reference range───────────●─────strong range]       │
│ Visual hook      [reference range────●────────────strong range]       │
│ Category fit     [reference range────────●────────strong range]       │
├───────────────────────────────┬──────────────────────────────────────┤
│ What supports this result     │ Review these first                   │
│ 4 checks in stronger range    │ 1. Make feed-size text easier to read│
│ 2 checks in typical range     │ 2. Separate the subject more clearly │
│ 1 check needs review          │ 3. Reduce title-text repetition      │
├───────────────────────────────┴──────────────────────────────────────┤
│ Category context, personalized prediction, and evidence disclosures  │
└──────────────────────────────────────────────────────────────────────┘
```

At 375 CSS pixels, the layout becomes one reading column in the same order.
The thumbnail, feed-size preview, and result summary appear before the scoring
profile.

## Visualizing the score

### 1. Framework result panel

The result begins with a full-width summary panel, not a large unsupported
number.

It contains:

- a state icon;
- the state label;
- the selected category;
- one plain-language explanation;
- one persistent limitation sentence;
- coverage and reference details in secondary text.

State treatments:

| State | Icon and shape | Color role | User-facing headline |
|---|---|---|---|
| Strong | Check inside a circle | Measured Green | **Strong match for {category}** |
| Mixed | Half-filled diamond | Measured Violet | **Mixed match for {category}** |
| Needs review | Exclamation inside a triangle | Corpus Coral | **Needs review for {category}** |
| Incomplete | Dotted circle | Muted neutral | **We could not complete the review** |

Color is never the only state indicator.

### 2. Scoring profile

Replace isolated donut gauges with seven aligned horizontal reference tracks.
Aligned tracks make criteria easier to compare and can show context that a
circle cannot.

Each row contains:

- criterion name;
- plain-language status;
- the candidate marker;
- category median marker;
- typical category range;
- stronger reference range;
- numeric value for users who want detail;
- disclosure for formula, coverage, and evidence.

The visible label is more important than the number:

```text
Small-screen readability
Strong for Education

[needs review | typical category range | stronger range]
                                     ● your thumbnail
                         ◆ category median
```

The track represents framework position. It never represents a probability of
views.

### 3. Visual evidence on the thumbnail

Selecting a criterion changes the visual evidence beside the image:

| Criterion | Visual treatment |
|---|---|
| Small-screen readability | 120-pixel preview, detected text boxes, and duration-badge collision area |
| Visual hierarchy | Saliency heatmap, primary focal region, and competing regions |
| Subject separation | Estimated subject boundary and foreground-background contrast view |
| Controlled clutter | Region map and visual-density overlay |
| Title-thumbnail complementarity | Detected thumbnail words beside overlapping and additional title terms |
| Emotional or visual hook | Semantic evidence and matched prompt themes, without pretending the result is spatial |
| Channel or niche fit | Category and optional recent-channel similarity comparison |

Semantic checks must not draw a fake bounding box when no spatial explanation
exists.

### 4. Priority review actions

Show at most three actions.

Each action:

- names the observed issue;
- suggests a review direction;
- links to the relevant overlay or evidence;
- avoids promising that the change will increase views.

Preferred examples:

- “Check whether the main text is still readable at feed size.”
- “Consider creating more separation between the subject and background.”
- “The thumbnail repeats most of the title. Consider letting the image add a
  different piece of information.”
- “The frame contains several competing focal regions. Confirm that the most
  important subject is still obvious.”

Avoid:

- “Fix this to increase CTR.”
- “This change will get more views.”
- “The model knows viewers will ignore this.”
- “Add a face because faces perform better.”

### 5. Category comparison

Show a sentence before the detailed distribution:

> This framework result is stronger than {percentile}% of measured
> {category} reference thumbnails.

Immediately follow it with:

> This percentile describes framework alignment, not historical performance.

When a category fallback is active:

> We used the general thumbnail reference because the selected category does
> not yet have enough examples for a stable comparison.

### 6. Personalized performance section

This section appears only after the framework and category sections.

Possible headlines:

- **The model leans above your channel’s usual range**
- **The model places this near your channel’s usual range**
- **The model leans below your channel’s usual range**
- **No personalized estimate is available**

The section includes:

- relative-lift interval;
- calibrated class probabilities;
- confidence or abstention reason;
- number of earlier uploads used;
- model and release version;
- the permanent public-view caveat.

It must not reuse the framework result’s color, label, or score field.

## User-facing result copy

### Strong match

Headline:

> Strong match for {category}

Body:

> Based on the checks we could complete, this thumbnail aligns well with our
> research-informed framework and sits in the stronger range of our {category}
> reference.

Limitation:

> This is a design assessment, not a prediction of CTR or views.

### Mixed match

Headline:

> Mixed match for {category}

Body:

> Some parts of the thumbnail align well with the framework, while a few areas
> may need another look. Start with the highlighted checks below.

Limitation:

> A mixed result does not mean the video will underperform.

### Needs review

Headline:

> Needs review for {category}

Body:

> Several checks sit outside the stronger range of our {category} reference.
> Review the highlighted areas before publishing, then decide what fits your
> audience and creative intent.

Limitation:

> A lower framework result does not mean the thumbnail cannot perform well.

### Incomplete review

Headline:

> We could not complete the review

Body:

> Some measurements were unavailable, so we do not have enough evidence for a
> fair overall result. The checks we completed are still shown below.

### Unusual candidate

Headline:

> This thumbnail is unusual for our reference set

Body:

> The measurements sit outside much of the material used to build this review.
> Treat the result as a rough comparison and rely more heavily on the visible
> evidence.

## New page: How we score your thumbnail

Route: `/how-we-score`

Navigation label:

> How scoring works

The existing technical `/method` page remains available for researchers and
course reviewers. The new page is the plain-language explanation for creators.
It links to `/method` as “Read the technical methodology.”

### Page metadata

Title:

> How we score your thumbnail | Thumbnail Signal

Description:

> Learn what Thumbnail Signal measures, how category references are built, what
> the machine-learning model predicts, and why no score can guarantee clicks or
> views.

### Page opening

Eyebrow:

> How scoring works

Heading:

> How we score your thumbnail

Introductory copy:

> We measure what is visible in your thumbnail, compare it with published
> design research and real YouTube references, then explain where it aligns and
> where it may need work. The result is a structured design review, not a
> promise of clicks.

Compact evidence line:

> {thumbnail_count} measured thumbnails · {eligible_rows} eligible outcomes ·
> {channel_count} channels · {category_count} category references

All values load from versioned artifacts. If an artifact is missing, the fact
is omitted rather than replaced by fallback marketing copy.

### Section 1: We turned design advice into measurable checks

Heading:

> We began with a question: what can we actually measure?

Copy:

> Thumbnail advice often sounds simple: make the subject clear, keep text
> readable, reduce clutter, and create curiosity. We reviewed published
> research and practitioner evidence behind those ideas, then translated them
> into checks a computer can repeat consistently.
>
> The framework covers small-screen readability, visual hierarchy, subject
> separation, controlled clutter, title-thumbnail complementarity, visual hook,
> and category or channel fit.

Visual:

A vertical seven-step framework profile. Hover and keyboard focus reveal one
plain-language sentence and one example measurement for each check. Do not use
seven identical cards.

### Section 2: We measured real thumbnails

Heading:

> We tested the checks on real creator history

Copy:

> We measured thumbnails from real YouTube channels across multiple
> categories. For the empirical study, a video could be graded only when it was
> old enough and had enough earlier uploads to build a fair channel baseline.
>
> We studied stronger, typical, and weaker videos. “Stronger” means the video
> performed above what its own channel history suggested, not simply that it
> came from a famous creator or had a large raw view count.

Visual:

Show the data path:

```text
Real channel histories
        ↓
Eligible long-form videos
        ↓
Expected views from earlier uploads
        ↓
Actual result compared with expected result
        ↓
Channel-held-out and chronological testing
```

### Section 3: Category changes the comparison

Heading:

> A gaming thumbnail should not be judged like a finance thumbnail

Copy:

> Categories develop different visual conventions. V5 takes the same
> measurements for every thumbnail, then compares the result with the selected
> category’s reference range.
>
> We tune those category comparisons using measured thumbnails and test whether
> category-by-criterion relationships remain stable on creators the model did
> not train on. We keep research and historical-performance findings separate
> when they disagree.
>
> We use one shared, regularized model so smaller categories can benefit from
> the full study. Category-specific calibration is published only when there
> are enough examples for a stable result. Otherwise, we use the general
> reference and tell you.

Visual:

Use one criterion track with two selectable category distributions, such as
Gaming and Finance, to demonstrate that the same measurement can occupy a
different contextual range. This is an explanatory visualization, not a claim
that either category requires one fixed style.

### Section 4: Your thumbnail is measured in seven ways

Heading:

> Seven checks, one visible explanation

Copy:

| Check | Plain-language question |
|---|---|
| Small-screen readability | Can important details and text survive at feed size? |
| Visual hierarchy | Is it clear what the viewer should notice first? |
| Subject separation | Does the main subject stand apart from the background? |
| Controlled clutter | Are there too many competing regions or details? |
| Title-thumbnail complementarity | Does the thumbnail add to the title instead of merely repeating it? |
| Emotional or visual hook | Does the image communicate a specific reveal, contrast, obstacle, or outcome? |
| Category or channel fit | Does the candidate make sense beside relevant content without simply copying it? |

Closing sentence:

> Faces are measured when present, but adding a face is never an automatic
> positive. Text is not required, and a no-text thumbnail is not penalized for
> lacking text.

### Section 5: The score is a comparison, not a probability

Heading:

> What your result means

Copy:

> The framework result shows how your thumbnail aligns with the checks and
> reference range we named. A category percentile tells you where that
> alignment sits among measured reference thumbnails.
>
> A score of 80 does not mean an 80% chance of success. “Strong match” does not
> mean the video is guaranteed to outperform. “Needs review” does not mean the
> thumbnail cannot work.

Visual:

Show an annotated scoring profile with separate labels for:

- framework position;
- category reference;
- measurement coverage;
- optional empirical prediction.

The optional performance result is physically separated below the framework
example.

### Section 6: Where machine learning is used

Heading:

> The model predicts relative performance, not universal quality

Copy:

> Our primary machine-learning task is regression. The model estimates whether
> a video may perform above or below the result expected from the creator’s own
> earlier history.
>
> We convert that continuous estimate into calibrated probabilities for below
> usual, near usual, and above usual performance. Those probabilities appear
> only when the relevant model passed its evaluation gates and the request
> provides enough context.
>
> The design framework remains separate. It explains what is visible and how
> the thumbnail compares with the declared research and category references.

Link:

> Read the technical methodology

### Section 7: What affects CTR and views

Heading:

> A thumbnail is only one part of the outcome

Copy:

> Click-through rate and views can be affected by the topic, title, audience,
> upload timing, recommendations, traffic source, competing videos, channel
> familiarity, current events, and factors we cannot observe from a public
> thumbnail.
>
> Public YouTube data does not give us another creator’s true impressions or
> click-through rate. We therefore use public views as an associational proxy
> and compare each eligible video with its own channel history.
>
> That is useful evidence, but it is not a controlled A/B test and cannot prove
> that changing the thumbnail caused a different outcome.

Persistent callout:

> A strong framework result can still receive few views. A thumbnail that needs
> review can still perform well. Use the result to improve your review process,
> not to replace your creative judgment or YouTube’s own testing tools.

### Section 8: Frequently asked questions

#### Does a strong match mean my thumbnail will get views?

> No. It means the thumbnail aligns well with the checks and reference named in
> the result. Topic demand, audience, title, distribution, timing, and many
> other factors can outweigh thumbnail design.

#### Can a thumbnail that needs review still perform well?

> Absolutely. The framework is a structured review tool, not a rulebook for
> every audience. The result helps you notice potential issues before
> publishing.

#### Did you study top creators?

> We studied real channels across multiple categories, including established
> creators. We do not assume a famous creator is automatically correct. A
> stronger-performing video is defined relative to that creator’s own earlier
> results, and the model is tested on channels it did not fit on.

#### Did you study top-performing videos?

> Yes, alongside typical and weaker videos. We need both sides of the
> comparison. “Top-performing” means above the video’s age-adjusted channel
> baseline, not simply a high raw view count.

#### Is this a CTR predictor?

> No. Public data does not expose true CTR for other creators. The framework is
> a design assessment, and any empirical prediction uses public views as a
> limited proxy.

#### Why do you ask for a category?

> Categories have different visual conventions. Category lets us compare your
> measurements with a more relevant reference instead of treating every
> thumbnail as if it belongs to the same feed.

#### Why should I add my channel?

> It is optional. A channel lets us compare the candidate with your recent
> thumbnails and may enable a personalized performance estimate when enough
> history is available.

#### Do you store my thumbnail?

> No. Uploaded images are measured in memory for the review and are not
> retained.

### Page closing

Heading:

> Use the score as a second set of eyes

Copy:

> Thumbnail Signal helps you inspect a draft consistently, understand the
> tradeoffs, and decide what to review next. You still know your audience,
> topic, and creative intent better than any general model.

Primary action:

> Review my thumbnail

Secondary action:

> Read the technical methodology

## API contract

### Quick and personalized analysis

Proposed route:

```text
POST /v3/analyses
```

Request:

```text
image       required
title       required
category    required
channel     optional
```

Response namespaces:

```json
{
  "summary": {
    "state": "strong | mixed | needs_attention | unavailable",
    "headline": "Strong match for Education",
    "explanation": "Plain-language result",
    "limitation": "This is a design assessment, not a prediction of CTR or views."
  },
  "framework": {
    "score": 0,
    "coverage": 0,
    "band": "strong",
    "criteria": []
  },
  "category_context": {
    "requested_category": "education",
    "reference_category": "education",
    "fallback_used": false,
    "percentile": 0,
    "reference_rows": 0
  },
  "performance_prediction": {
    "available": false,
    "mode": "cold_start | personalized | unavailable",
    "reason": "Channel context was not provided.",
    "relative_lift": null,
    "class_probabilities": null
  },
  "recommendations": [],
  "overlays": {},
  "evidence": {}
}
```

The numeric values above are schema placeholders, not example claims.

### Evidence requirements

Every response includes:

- framework version;
- category-reference version;
- model version when used;
- reference row and channel counts;
- measurement coverage;
- fallback reason;
- release-gate state;
- artifact hashes or stable evidence identifiers;
- image-retention policy.

## Accessibility and responsive requirements

- Meet WCAG 2.2 AA.
- Every state uses text, icon shape, and accessible naming in addition to color.
- Every scoring track has an equivalent text description.
- Criterion rows and disclosures are keyboard operable.
- Selecting a criterion moves no keyboard focus unexpectedly.
- Overlay toggles expose pressed state.
- The 120-pixel preview has meaningful alternative text.
- Charts have a table or structured text alternative.
- Reduced-motion preferences remove animated marker movement.
- The interface works at 375 CSS pixels without page-level horizontal scroll.
- Touch targets are at least 44 by 44 CSS pixels where practical.
- Loading uses a structured skeleton and a plain-language status message.
- Error states retain the uploaded preview when retry is safe.

## Loading, error, and unavailable states

### Loading

Preferred copy:

> Reviewing your thumbnail
>
> Checking feed-size readability, visual structure, visible text, title match,
> and category context.

### Category reference unavailable

> We could not load the selected category reference. This review uses the
> general reference and labels that fallback clearly.

### OCR unavailable

> We could not reliably read the visible text. Text-based checks are incomplete,
> but the other measurements are still available.

### Semantic model unavailable

> Title match and visual-hook checks are unavailable. We did not substitute a
> guessed score.

### Personalized context unavailable

> We could not build enough recent channel history for a personalized estimate.
> Your framework and category review are still available.

### Low measurement coverage

> We completed some checks, but not enough for a fair overall result.

## Analytics and privacy

- Uploaded thumbnail bytes are measured in memory and are not retained.
- Titles and channel identifiers are not stored in product analytics by
  default.
- Aggregate analytics may record category, result state, coverage band,
  fallback state, latency, and error type.
- Analytics must not record the image, OCR text, title text, or raw channel
  history without a separate, explicit consent flow.

## Migration from V4.1

1. Freeze and preserve all V4.1 release artifacts and routes.
2. Publish versioned V5 framework and category-reference configurations.
3. Add the cold-start category-aware ablation to identical evaluation folds.
4. Build category calibration with leakage-safe training-fold references.
5. Add `POST /v3/analyses` without changing the V2 contract.
6. Implement the new result summary and aligned scoring-profile visualization.
7. Add `/how-we-score` and retain `/method` for the technical account.
8. Add responsive, keyboard, screen-reader, unavailable-state, and copy tests.
9. Publish cold-start predictions only if their independent gates pass.
10. Promote V5 only after the frontend reads verified V5 artifacts with no
    fallback metrics.

## Required tests

### Backend and model

- Training labels use strictly earlier channel history.
- No channel overlaps across grouped folds.
- No future or simultaneous outcomes leak into chronological features.
- Category calibration is fit inside each training fold.
- Small-category fallback is deterministic.
- Missing OCR or semantic measurements reduce coverage rather than insert
  substitute values.
- Cold-start requests never require or read channel-history features.
- Personalized requests fail closed when the verified model is unavailable.
- Negative controls remove the claimed incremental gain.
- Artifact paths, versions, schemas, and hashes verify before inference.

### Product and copy

- Quick review completes with image, title, and category only.
- Channel remains optional and clearly explains its benefit.
- Strong, mixed, needs-review, and incomplete states render with text and shape.
- The limitation sentence remains visible in every completed result.
- A framework score never appears inside a performance-probability field.
- A performance class never appears when its gate or context is unavailable.
- Category fallback is stated next to the result.
- At most three priority actions appear.
- Every action links to the relevant visual or semantic evidence.
- The result remains usable without color, pointer hover, or animation.
- No interface copy says “CTR score,” “viral score,” “guaranteed,” or “industry
  standard.”
- No copy says that a score of N means an N percent chance of success.

### How-scoring page

- Study counts load from verified artifacts.
- Missing artifacts remove unsupported facts instead of showing fallback
  numbers.
- The page separates framework, category context, and machine learning.
- The page defines stronger performance relative to channel history.
- The page states that stronger and weaker videos were both studied.
- The limitations and FAQ are keyboard and screen-reader accessible.
- The page links to the technical methodology and the review flow.

## Acceptance criteria

V5 is ready to release only when:

- a first-time creator understands the result without opening methodology;
- the visual summary communicates state before the numeric score;
- every numeric score has a named reference and coverage value;
- the creator can identify the three most useful review actions;
- the category comparison is honest about fallback and sample support;
- framework and performance language cannot be confused;
- the quick-review path remains useful if cold-start prediction is withheld;
- personalized predictions remain artifact-backed and gate-controlled;
- the new explanation page accurately represents the implemented pipeline;
- mobile and assistive-technology users receive the same evidence and caveats;
- every V5 claim is traceable to a versioned configuration, artifact, or source.

## Non-goals

V5 does not:

- predict another creator’s private CTR;
- promise views or virality;
- claim that top creators define universal design quality;
- copy a creator’s visual style;
- replace YouTube’s own thumbnail A/B testing;
- turn weak historical association into causal advice;
- hide research-versus-corpus disagreement;
- force a personalized prediction when channel history is unavailable;
- reduce the product to one opaque number.

## Release language

Preferred short description:

> Thumbnail Signal reviews your thumbnail against a research-informed framework
> and category references, then shows what looks strong and what may need
> attention. Add your channel for a more personalized comparison.

Required short caveat:

> A strong result does not guarantee clicks or views.

Prohibited release language:

- “AI CTR checker”
- “Predict your exact CTR”
- “Guaranteed to improve views”
- “Scientifically proven thumbnail formula”
- “The same system used by every top creator”
- “Pass this score and your video will perform”
