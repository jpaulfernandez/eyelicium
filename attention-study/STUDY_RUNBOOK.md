# Eyelicium Choice Study Runbook

Last updated: 2026-07-28  
Active study: `first-look-general-v1`  
Schema: `4`  
Reference commit: `ce68aa7`

## Purpose

The Eyelicium choice study measures which thumbnail catches a participant's eye first when
several thumbnails appear together without titles, channel names, view counts,
or performance labels.

The result is a behavioral attention proxy. It is not eye tracking, click-through
rate, watch intent, or a universal thumbnail-quality score.

## What we are trying to achieve

The central research question is:

> When a person sees a feed-like set of thumbnails without titles or channel
> names, which visual properties make one thumbnail more likely to be selected
> first?

More precisely, the study estimates:

```text
P(thumbnail is selected first |
  competing thumbnails,
  screen position,
  desktop or mobile protocol,
  content category,
  participant profile)
```

This definition matters. Attention is relational: the same thumbnail may stand
out in one set and disappear in another. The study is therefore not trying to
discover a universal “good thumbnail” formula. It is trying to learn which
visual signals consistently improve first-look selection under controlled,
feed-like competition.

The study should let us answer four questions:

1. Which measurable visual cues are associated with first-look selection?
2. Are those cues stable across unseen thumbnails, source channels, categories,
   participants, and desktop or mobile layouts?
3. Can a model predict the selected thumbnail better than chance and simple
   category-and-position baselines?
4. Which parts of the existing Eyelicium rubric are supported by
   behavioral attention data, which are unrelated, and which new dimensions
   may be missing?

Candidate cues include focal-subject clarity, figure-ground separation,
feed-size legibility, contrast, saturation, color relationships, text amount,
face presence and expression, visible emotion, visual novelty, composition,
clutter, object count, and curiosity or consequence cues. These are hypotheses
to test, not conclusions built into the label.

Participant choice is the behavioral target. Computer-vision measurements,
image embeddings, and AI-generated visual tags are inputs used to explain or
predict that choice. An AI agent's opinion about whether a thumbnail is
attention-grabbing must never replace the participant label.

Because the stimulus pool covers ten broad categories, the primary question is
general first-look attention rather than educational-video attention.
Category remains a controlled context variable so we can detect genuinely
category-specific patterns instead of assuming that one rule fits every feed.

## How machine learning will answer the question

The analysis connects behavior to visible image evidence:

```text
participant choices
        ↓
one selected and several non-selected exposures per trial
        +
image measurements, blinded vision tags, and image embeddings
        ↓
set-aware classification and ranking
        ↓
held-out validation, interpretation, and uncertainty
        ↓
research finding → product evidence → possible future rubric revision
```

### Primary ML task

The primary task is set-aware classification or ranking: given all thumbnails
shown in a trial, predict which one the participant selects. A conditional
softmax, conditional logistic model, or equivalent ranking loss preserves the
competition that generated the answer.

We will compare models in a fixed sequence:

1. random chance: `1/20` on desktop and `1/10` on mobile;
2. screen position, category, protocol, and participant-profile controls;
3. the current rubric's image-only measurements;
4. interpretable visual measurements and audited vision tags;
5. direct image embeddings;
6. the combined feature model.

This ablation sequence tells us whether the existing rubric contains behavioral
attention signal, whether new interpretable cues add signal, and whether an
opaque image representation predicts something the rubric cannot yet explain.

### Secondary ML task

The secondary task is regression on each thumbnail's smoothed selection rate.
It gives the project a clear continuous target and supports thumbnail-level
comparisons, but it discards some choice-set context and has only about 20
judgments per thumbnail. It is therefore secondary to the grouped choice model.

### What the model should produce

The research output should include:

- a probability or rank within a specified comparison set;
- held-out performance by protocol and category;
- calibrated uncertainty rather than a bare score;
- global associations showing which visual factors repeatedly matter;
- per-thumbnail evidence showing which measured factors influenced a result;
- ablations showing the value of the existing rubric, vision tags, and image
  embeddings separately.

Feature importance, model coefficients, or SHAP values describe model
associations; they do not by themselves prove that changing a feature will
cause more attention. Recommendations should be limited to patterns that are
stable across held-out channels, resamples, and relevant subgroups.

## How this connects to Eyelicium

Eyelicium exposes a fixed seven-criterion, research-informed rubric. The choice
study supplies a new kind of evidence:
direct participant behavior under visual competition. It does not supply CTR,
views, watch behavior, or title effects.

The study can evaluate the image-facing parts of the current rubric as follows:

| Existing criterion | What the choice study can test |
| --- | --- |
| Small-screen readability | Whether feed-size text and visual-detail retention relate to first selection |
| Visual hierarchy | Whether one clear focal region and concentrated saliency relate to first selection |
| Subject separation | Whether foreground/background contrast and boundary clarity relate to first selection |
| Controlled clutter | Whether region count, saliency spread, and complexity help or hurt attention |
| Emotional or visual hook | Whether visible emotion, consequence, surprise, or curiosity cues relate to selection |
| Category fit | Whether learned attention patterns vary by category; this study does not directly validate “fit” to a proposed category |
| Title-thumbnail complementarity | Not tested, because titles are intentionally hidden |

The overall Eyelicium rubric may still measure useful communication or design
qualities that are not first-look attention drivers. A weak relationship with
selection is not automatic evidence that a criterion is useless; it means the
criterion should not be marketed as empirically attention-predictive.

### Phase 1: add a separate research layer

The first product integration should not change the fixed design score or
recommendations. Add a separately labelled **First-look attention evidence**
section, following the app's existing separation between its fixed framework
and experimental models.

For a single thumbnail, the app can compare the model output with frozen,
balanced reference sets and report an attention percentile for a named
protocol. For two or more candidate thumbnails, the stronger and more faithful
use case is to rank the variants within the same simulated comparison context.

The response and interface should expose:

- study and model version;
- protocol and reference population;
- model-estimated rank or reference percentile;
- uncertainty interval;
- held-out validation performance;
- the strongest supported visual associations;
- a plain warning that the result is not CTR, view, or performance prediction;
- `decision_role: research_only` and `rubric_affected: false`.

The app should avoid presenting a context-free universal 0–100 “attention
score.” If a 0–100 display is needed, it must be a percentile against a named,
frozen reference panel and must say so next to the value.

### Phase 2: audit the existing rubric

Use the seven current criterion scores and their subfeatures as model inputs,
then run leave-one-family-out and add-one-family-at-a-time ablations. This
creates an evidence table for every criterion:

- supported as a stable attention correlate;
- mixed or category/protocol dependent;
- useful for design review but not supported as an attention correlate;
- not evaluated by this study;
- missing from the current rubric.

This audit can immediately improve rubric documentation and evidence labels
without changing any weight.

### Phase 3: consider a versioned attention-informed rubric

Only after successful held-out validation and replication should study results
affect scoring. Any change must create a new rubric version; it must not
silently rewrite the fixed rubric.

Possible outcomes are:

| Evidence outcome | Product and rubric action |
| --- | --- |
| Existing criteria predict held-out choices with stable directions | Cite the study as behavioral support and consider frozen, versioned calibration in the next rubric |
| The model predicts choices, but only through opaque embeddings | Keep it as a separate ranking tool; do not manufacture explanatory rubric advice |
| A new audited visual factor adds stable signal | Propose a new criterion or subfeature in a future rubric version |
| Effects differ materially by category or protocol | Keep a fixed core rubric and disclose contextual attention evidence separately |
| The study does not beat strong baselines reliably | Publish the negative result and do not add an attention score or change rubric weights |
| Title-related evidence is needed | Run a separate experiment in which title exposure is deliberately manipulated |

If attention-derived weights are eventually adopted, freeze them in a
versioned configuration and record:

- `study_version` and participant sample;
- stimulus and source-channel split;
- desktop and mobile validation results;
- feature and tag schema versions;
- model, calibration, and reference-panel hashes;
- an explicit `learned_from_attention: true` provenance field;
- the limitations and promotion decision.

### Promotion gates

The research layer must remain separate unless all of the following are true:

- structurally valid and balanced participant data;
- leakage-safe holdout by thumbnail and preferably source channel;
- improvement over chance, position/category controls, and the current-rubric
  baseline on held-out data;
- calibrated results with uncertainty intervals;
- stable conclusions across resamples and the protocols in which the feature
  will be used;
- category and familiarity analyses that reveal material failure modes;
- human audit of a sample of AI-generated tags;
- documented ablations and an untouched test set;
- replication on a new stimulus set or participant sample before changing the
  creator-facing rubric.

The desired end state is not simply “an AI attention score.” It is a traceable
chain from real participant choices, through a validated model, to honest and
actionable evidence in the app. If that chain is weak, the product should say
so and leave the rubric unchanged.

## Current study design

- 500 unique thumbnails from 307 source channels.
- 10 broad content categories, with 50 thumbnails per category:
  education, entertainment, gaming, technology, news and politics, music and
  podcasts, food and cooking, fitness and health, finance and business, and
  lifestyle and vlogs.
- 25 fixed grids distributed through 5 recruitment packs.
- 10 rounds per participant.
- Titles and channel identities remain hidden.
- Thumbnail positions and trial order are randomized deterministically per
  session.
- The target is 20 judgments per thumbnail within each protocol.

| Protocol | Choices per round | Category balance | Completed-session target |
| --- | ---: | --- | ---: |
| `desktop20` | 20 | Two thumbnails from every category | 50 |
| `mobile10` | 10 | One thumbnail from every category | 100 |

Desktop and mobile are separate experiments because the chance baseline and
visual layout differ. Do not pool their results into one target without
explicitly modeling the protocol.

## Before recruiting participants

1. Confirm the production URL is publicly accessible in a signed-out browser.
2. Confirm the Vercel project is connected to the private Blob store through
   OIDC.
3. Complete one test session on every protocol that will be recruited.
4. Confirm the completion page says **Uploaded securely**.
5. Confirm the expected event objects exist in Blob storage.
6. Run the exporter once and inspect `summary.json` and `trials.csv`.
7. Freeze the application at the reference commit before recruitment starts.

Use `?reset` only for researcher testing:

```text
/?reset
/?pack=p02&variant=a&reset
```

Do not add `reset` to participant links. The normal saved session prevents a
participant from accidentally starting over.

If the protocol, thumbnails, questions, or event schema must change after
recruitment begins, pause collection and create a new study version. Do not mix
changed records under `first-look-general-v1`.

## Pilot-test validation

A fully completed 10-round session should create 12 objects:

```text
first-look-study/first-look-general-v1/<session-id>/
  <session-id>.start.json
  <session-id>.trial-01.json
  ...
  <session-id>.trial-10.json
  <session-id>.complete.json
```

For one completed test session, the exported summary should contain:

```json
{
  "blobObjects": 12,
  "uniqueEvents": 12,
  "sessions": 1,
  "completedSessions": 1,
  "incompleteSessions": 0,
  "trialEvents": 10,
  "malformedObjects": []
}
```

Those exact counts apply only when the store contains that single completed
test. Partial sessions are expected to contain a start event and any completed
trials, without a completion event.

The app uploads the start, every trial, and the completion separately. A
participant does not need to finish before earlier answers are synchronized.
Retries overwrite the same stable event path instead of creating duplicate
events.

## Recruitment allocation

### Desktop

Recruit 10 completed sessions for each pack:

```text
/?pack=p01
/?pack=p02
/?pack=p03
/?pack=p04
/?pack=p05
```

Total: 50 completed sessions and 500 complete-session trial rows.

### Mobile

Recruit 10 completed sessions for every pack and variant combination:

```text
/?pack=p01&variant=a
/?pack=p01&variant=b
```

Repeat both variants through `p05`.

Total: 100 completed sessions and 1,000 complete-session trial rows.

Track completed sessions per recruitment cell, not merely link opens or session
starts. If more participants are needed, add them evenly across every cell. For
example, increasing from 10 to 12 completions in every cell preserves exposure
balance.

## Data recorded

The study records:

- anonymous participant and session UUIDs;
- study, pack, protocol, mobile variant, grid, and trial identifiers;
- selected stimulus and selected screen position;
- the complete randomized stimulus order;
- response and preload timing;
- pointer or keyboard input;
- YouTube usage frequency and broad-content familiarity;
- coarse viewport, screen, touch, pixel-ratio, and timezone information;
- event occurrence and server receipt timestamps.

It does not ask for a name or email and does not use a webcam.

## Exporting after collection

From the standalone repository:

```bash
cd /Users/polaris/projects/aim/yt-thumbnail-predictor/attention-study
vercel login
vercel link
vercel env pull .env.local
pnpm study:export
```

`vercel login` is needed only when the local CLI session is no longer valid.
OIDC credentials are short-lived, so pull the environment again if access has
expired. Never paste credentials into notes, source files, or chat.

The exporter writes a timestamped directory under:

```text
/Users/polaris/projects/aim/yt-thumbnail-predictor/artifacts/study/exports/
```

It produces:

- `events.ndjson`: immutable event envelopes for audit and reconstruction;
- `trials.csv`: one row per recorded choice;
- `summary.json`: session counts, protocol balance, and malformed-object report.

The private identity map is stored separately at:

```text
/Users/polaris/projects/aim/yt-thumbnail-predictor/artifacts/study/first-look-general-v1-source-map.json
```

Back up the export directory and private source map in private storage. Keep an
untouched raw copy, and perform cleaning only in a new processed-data directory.
A database is not required at this study size.

## Required quality checks

### Event and session integrity

For every completed session, verify:

- exactly one start event, 10 distinct trial events, and one completion event;
- trial indices are exactly `0` through `9`;
- participant ID, session ID, pack, protocol, variant, and choice-set size are
  consistent;
- every trial grid belongs to the assigned pack;
- every stimulus order contains the expected unique thumbnails;
- selected position points to the selected stimulus;
- the completion event reports 10 completed trials;
- no malformed or unreadable objects are present.

### Recruitment balance

Verify:

- completed counts meet the target in every pack and variant cell;
- each thumbnail has the intended number of completed-session exposures;
- desktop and mobile counts are reported separately;
- category and screen-position exposure are balanced;
- incomplete sessions remain identifiable and are not silently counted as
  completed.

### Timing quality

Inspect response-time and preload-time distributions before defining exclusions.
Flag impossible or extreme technical values, but do not remove observations
based on whether their choices help the hypothesis. Document any timing rule
before comparing thumbnail outcomes.

### Primary analysis population

Use completed, structurally valid sessions for the primary ML dataset. Retain
partial sessions in the raw export and report their count. They may be used for
dropout or technical diagnostics, but not mixed into the primary target without
a separate analysis plan.

## Dataset to build for ML

Create an exposure-level table by expanding each trial into one row for every
thumbnail shown:

| Field | Meaning |
| --- | --- |
| `session_id` | Anonymous participant session |
| `trial_index` | Round within the session |
| `stimulus_id` | Thumbnail shown |
| `selected` | `1` for the chosen thumbnail, otherwise `0` |
| `position` | Randomized screen position |
| `category` | Broad content category |
| `protocol_mode` | `desktop20` or `mobile10` |
| `response_time_ms` | Time to first selection |
| visual features | Pixels, embeddings, or blinded visual tags |

A completed desktop session produces 200 exposure rows with 10 positive labels.
A completed mobile session produces 100 exposure rows with 10 positive labels.
Keep all rows from the same trial together during training and evaluation.

## Recommended modeling plan

### Primary task: grouped classification or choice ranking

Predict which displayed thumbnail is selected within each trial.

1. Start with a chance baseline: `1/20` desktop and `1/10` mobile.
2. Add a category-and-position baseline.
3. Add direct thumbnail embeddings or image-model features.
4. Add interpretable visual tags.
5. Normalize model scores within each trial and evaluate the selected item.

Useful metrics include held-out log loss, Brier score, top-1 choice accuracy,
mean reciprocal rank, and PR-AUC for the exposure-level binary label. Report
results separately by protocol and category.

### Secondary task: regression

For each thumbnail, model a smoothed selection rate:

```text
selections / completed-session exposures
```

Use binomial or beta-binomial shrinkage instead of treating a raw rate from 20
judgments as perfectly measured. Suitable metrics include MAE, RMSE, and
Spearman correlation on held-out thumbnails.

The grouped choice task should be the primary result because it preserves the
actual competition participants saw. The aggregate regression is useful as a
clear secondary ML demonstration.

## Leakage controls

- Split by thumbnail, not by exposure row.
- Prefer a channel-grouped holdout using the private `channelKey` so thumbnails
  from one source channel do not appear in both train and test.
- Keep all rows from one trial and session in the same partition.
- Do not let a vision-tagging agent see participant choices, selection rates,
  titles, channel identities, or the test split.
- Fit preprocessing, feature selection, and calibration using training data
  only.
- Keep desktop and mobile separate unless protocol is explicitly modeled and
  results are also reported separately.

## Vision-agent tagging

Use AI tagging as an interpretable feature layer, not as a replacement for
participant labels.

1. Freeze the participant outcomes first.
2. Define a fixed visual-tag schema before tagging.
3. Show the agent only the thumbnail image and opaque stimulus ID.
4. Candidate tags include on-image text amount, face count, visible emotion,
   dominant color, contrast, saturation, focal-subject size, clutter, object
   count, composition, and curiosity cues.
5. Human-audit a random 10 to 20 percent of tags.
6. Compare direct image features, tags only, and the combined model as an
   ablation study.

## Known limitations

- A first click or tap is only a proxy for visual attention.
- Titles, channels, personalization, familiarity with a creator, and watch
  history are intentionally absent.
- Balanced category grids are more controlled than a real personalized feed.
- The two onboarding questions do not measure detailed category preferences.
- Anonymous sessions cannot prove that the same person did not participate on
  multiple devices.
- Twenty judgments per thumbnail are appropriate for an initial study, but
  uncertainty intervals and shrinkage remain important.
- Results apply to the sampled thumbnails and participant population, not every
  YouTube user or video.

## What to bring back after the study

Return with:

1. the entire timestamped export directory;
2. `summary.json`, `events.ndjson`, and `trials.csv`;
3. the private `first-look-general-v1-source-map.json`;
4. the protocol or protocols recruited;
5. completed counts for every pack and mobile variant;
6. notes about technical problems, participant confusion, or protocol changes;
7. no credentials or access tokens.

The next working session will:

1. validate every event and completed-session sequence;
2. produce a data-quality report and documented exclusion table;
3. determine whether any recruitment cells need topping up;
4. construct the exposure-level classification dataset;
5. construct the smoothed thumbnail-level regression target;
6. freeze leakage-safe train, validation, and test splits;
7. run baselines before vision tagging;
8. tag and audit visual attributes;
9. train, evaluate, and compare the classification and regression models;
10. audit every current rubric criterion through controlled ablations;
11. write the study findings with uncertainty and limitations;
12. produce a product decision record: keep the result research-only, add a
    separate first-choice evidence panel, or propose a future rubric.

Do not begin model tuning until the raw export, quality report, analysis
population, and data split have been frozen.
