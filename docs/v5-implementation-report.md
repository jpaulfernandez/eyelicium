# V5 implementation report

## Decision

V5 is locked as the active creator-facing product:

> A research-backed, category-aware thumbnail review using ML-assisted
> measurements, one fixed seven-criterion rubric, and label-free creator
> references.

The fixed V5 score does not predict CTR, views, or video performance. The web
application and canonical API contain no legacy performance-prediction field.
They now expose a separate V5.1 multi-task research check. Its category
classification is usable as a suggestion; its regression is explicitly not
decision-grade.

## Implemented execution

| Stage | Implementation |
|---|---|
| Inputs | Thumbnail image, proposed title, confirmed category |
| Measurements | Structural computer vision, OCR, and frozen semantic models |
| Judgment | Deterministic rubric in `config/v5/rubric.yaml` |
| Context | Category score distributions with no performance labels |
| Output | Strong alignment, mixed alignment, needs review, or unavailable |
| Experimental layer | Official-category suggestions and regression research trace |

The declared weights are:

| Criterion | Weight |
|---|---:|
| Small-screen readability | 20% |
| Visual hierarchy | 15% |
| Subject separation | 15% |
| Controlled clutter | 15% |
| Title-thumbnail complementarity | 20% |
| Emotional or visual hook | 10% |
| Category fit | 5% |

Categories change only the comparison distribution. They do not learn or adjust
the rubric weights.

## Active artifacts

- `config/v5/framework.yaml`
- `config/v5/rubric.yaml`
- `artifacts/v5/category-rubric-reference.json`
- `artifacts/v5/category-reference.json`
- `artifacts/v5/implementation-manifest.json`
- `config/v5/multitask-runtime.yaml`
- `artifacts/v5/multitask-model.pt`
- `artifacts/v5/multitask-preprocessor.joblib`
- `artifacts/v5/multitask-evaluation.json`

The reference builders use frozen structural, semantic, and OCR feature
matrices across 42,488 thumbnails. The artifacts explicitly record that view
and performance labels were not used.

## Active API and interface

- `GET /v5/version`
- `POST /v5/analyses`
- `/score`
- `/how-we-score`

The score interface requests only image, title, and category. Results expose:

- overall framework state and coverage;
- annotated image and feed-size preview;
- all seven criterion scores and declared weights;
- up to three review priorities;
- category percentile and fallback;
- a separate official-category suggestion;
- a collapsed, non-decision-grade regression trace with held-out validation;
- artifact paths and hashes;
- image-retention policy.

## Research layers

The earlier V4.1 contextual predictor and V5 cold-start experiment remain
archived. The newer V5.1 shared-trunk experiment is invoked by the active V5
route only after the fixed review completes. It is shown in a separate result
section and cannot alter the score, percentile, or recommendations.

The archived V5 performance specification is
`docs/archive/v5-performance-experiment.md`.

## Verification contract

V5 is releasable when:

1. category and rubric artifacts verify their source hashes;
2. the API schema rejects the legacy performance-prediction namespace;
3. the review route requires no channel context;
4. category fallback is disclosed;
5. the score is withheld below 80% coverage;
6. unit, type, build, accessibility, and mobile-flow checks pass;
7. the implementation manifest verifies all active files;
8. the experimental model, preprocessor, and evaluation hashes verify before
   runtime loading.
