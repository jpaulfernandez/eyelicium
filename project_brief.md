# Eyelicium — Project Brief

**Status:** Active V5 review system with experimental V5.1 model layer  
**Project type:** Academic, ML-assisted YouTube thumbnail review tool  
**Core principle:** Help creators inspect visual design and attention signals without claiming to predict CTR, views, virality, or causal video performance.

## The problem

Creators need useful feedback on a thumbnail before publishing, but a thumbnail’s eventual views depend on many factors beyond its image. Eyelicium therefore evaluates the *design evidence available before publication* rather than presenting an unreliable performance forecast.

It answers four distinct questions:

1. Does the thumbnail align with a fixed visual-design framework?
2. How does that alignment compare with thumbnails in the creator-selected category?
3. What official YouTube category does the image/title combination appear to suggest?
4. When comparing two drafts, which one is more likely to attract a first look under the study conditions?

## Active product: V5 fixed design review

The creator-facing result accepts a thumbnail, proposed title, and creator-confirmed category. It combines pretrained semantic models, OCR, and deterministic computer-vision measurements in a **fixed, versioned seven-criterion rubric**.

| Criterion | Weight |
|---|---:|
| Small-screen readability | 20% |
| Title–thumbnail complementarity | 20% |
| Visual hierarchy | 15% |
| Subject separation | 15% |
| Controlled clutter | 15% |
| Emotional or visual hook | 10% |
| Category fit | 5% |

Measurements are converted to signed percentiles against frozen references, then combined using these fixed weights. The score is withheld when less than 80% of the declared measurement weight is available. The selected category changes only the comparison distribution—not rubric weights, recommendations, or the score itself.

Results are expressed as `strong`, `mixed`, `needs_attention`, or `unavailable`, with criterion-level evidence, feed-size previews, overlays, and suggested review priorities.

## AI and model components

### 1. Frozen visual and semantic evidence

- Pinned `openai/clip-vit-base-patch32` supplies image/title embeddings and semantic similarity signals.
- OpenCV and OCR measure saliency, contrast, foreground/background separation, clutter, text, faces, geometry, and feed-size legibility.
- These features support the V5 rubric and feed the experimental models. The semantic models are not fine-tuned on view outcomes.

### 2. V5.1 multi-task supervised model — experimental

A PyTorch shared-trunk network predicts two separate targets from pre-publication information:

```text
combined features
  → Linear(…, 96) → LayerNorm → GELU → Dropout
  → Linear(96, 48) → GELU → Dropout
  ├─→ 13-class official YouTube category head
  └─→ channel-normalized view-residual head
```

Inputs include frozen CLIP image/title embeddings, structural and OCR measurements, category-independent semantic signals, and title-format features. Image and title embeddings are each reduced to 32 PCA components; imputation, PCA, and scaling are fit only inside each training fold.

Evaluation uses five-fold stratified group cross-validation by channel, with three seeds (17, 29, 43), so a channel cannot appear in both training and validation for a fold.

| Task | Result | Product use |
|---|---:|---|
| Official-category classification | 0.5639 macro F1; 0.7479 top-2 accuracy | Up to three category suggestions; creator confirmation remains authoritative |
| Relative-performance regression | R² 0.0030; pairwise accuracy 0.5328 | Research trace only; **not decision-grade** |

The regression target is `log((views + 1) / (expected prior-channel views + 1))`. It is not CTR, does not establish thumbnail causality, and failed the product threshold of R² ≥ 0.10. It cannot affect the V5 score, band, percentile, recommendations, or A/B winner.

### 3. First-look attention model — research preview

For A/B comparison, a regularized conditional-logit model estimates whether visual evidence leans toward draft A or B attracting attention first. It was trained on 330 human forced-choice trials from 33 completed participants, using 19 visual measurements, category controls, exact position controls, and distinct mobile/desktop protocols.

The model uses no titles, views, CTR, or channel-performance labels. It returns an A lean, B lean, or `too_close` only when the score gap and bootstrap stability support a result. This is an early-attention association under the study setup—not a performance prediction or eye-tracking claim.

## Data basis

- **Design reference:** 42,488 frozen thumbnails from 413 channels; view and performance labels are explicitly excluded from the active V5 reference.
- **V5.1 supervised experiment:** 28,295 supported rows from 390 channels across 13 official YouTube categories.
- **Attention study:** 500 stimuli, with the packaged initial model trained from 330 usable first-choice trials.

Category-specific references require at least 500 thumbnails from 8 channels; otherwise the system falls back to a disclosed general reference.

## User experience and technical delivery

The main application is a Next.js frontend backed by FastAPI. A review produces an annotated report with the fixed framework score, category context, criterion breakdown, and a separately labelled **Experimental model check**. A/B analysis runs both V5 reviews plus the attention comparison in parallel.

Uploaded thumbnail bytes are measured in memory and are not retained. The optional channel context is separate from the V5 scoring contract.

## Important boundaries

- Eyelicium does **not** predict CTR, views, virality, or which video will perform best.
- A category suggestion never overwrites the creator’s selected category.
- Category references describe observed conventions; they do not prove that conventional thumbnails are better.
- The fixed rubric is explainable and deliberately insulated from supervised performance labels.
- The experimental regression result is kept visible as a negative result rather than promoted into a product claim.

## Current state and next priorities

V5 is locked as the active creator-facing system. V5.1 classification is useful as a confirmation-required suggestion; the regression head remains research-only. The first-look model is a limited research preview and needs a larger, balanced study before stronger claims or broader generalization.

Priority follow-up work:

1. Expand and balance the human first-look study, preserving separate mobile and desktop analysis.
2. Replicate attention findings in additional categories rather than silently pooling them.
3. Improve category-probability calibration before presenting probability-like confidence.
4. Continue treating performance regression as a failed gate unless future, leakage-controlled evaluation materially clears the declared threshold.

## Key internal references

- `v5.md` — active product contract
- `docs/model-training-and-comparison.md` — full model, evaluation, and A/B methodology
- `docs/v5-multitask-experiment.md` — supervised V5.1 experiment
- `docs/attention-study.md` — participant-study design and safeguards
- `config/v5/framework.yaml` and `config/v5/multitask-runtime.yaml` — executable contracts
- `artifacts/v5/multitask-evaluation.json` and `artifacts/attention/first-look-general-v1.json` — sealed evaluation/model artifacts
