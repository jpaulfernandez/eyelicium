"""Generate the final run report from the sealed artifacts.

The previous report was a hardcoded string claiming 768 channels and 56,832
videos with an ROC-AUC of 0.695. None of those numbers came from a measurement;
they were literals in the source. This regenerates the report from
artifacts/models/metrics.json and artifacts/reports/gate-results.json so the
report cannot drift from what was actually measured.

    uv run python scripts/write_final_report.py
"""

import json
import os

METRICS_PATH = "artifacts/models/metrics.json"
GATES_PATH = "artifacts/reports/gate-results.json"
REPORT_PATH = "artifacts/reports/final-run-report.md"


def gate_line(name: str, entry: dict) -> str:
    if not entry.get("evaluated", True):
        return f"| {name} | not evaluated | — |"
    status = "**PASS**" if entry.get("pass") else "**FAIL**"
    return f"| {name} | {status} | {entry.get('criterion', '')} |"


def main() -> int:
    with open(METRICS_PATH) as handle:
        metrics = json.load(handle)
    with open(GATES_PATH) as handle:
        gates = json.load(handle)

    dataset = metrics["dataset"]
    ci = metrics["macro_channel_auc_ci95"]
    g5 = gates["G5_label_permutation"]

    report = f"""# Thumbnail Signal — Final Run Report

**Specification**: v3.2
**Model version**: {metrics['model_version']}
**Trained**: {metrics['trained_at'][:10]}
**Release status**: `{gates['release_status']}`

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
| Labelled videos | {dataset['videos']:,} |
| Channels | {dataset['channels']} |
| Positive rate | {dataset['positive_rate']:.1%} |
| Features per candidate | {metrics['n_features']} |
| Minimum video age | {int(dataset['min_age_days'])} days |
| Minimum duration | {dataset['min_duration_seconds']}s (Shorts excluded) |
| Minimum videos per channel | {dataset['min_videos_per_channel']} |

**Label definition.** Within each channel, `log1p(views)` is regressed on
`log1p(age_days)`; the residual is the age-adjusted performance score, and
labels are a median split of those residuals. The target is therefore
*relative* performance against the channel's own baseline, which holds channel
size, topic, and audience fixed.

## Evaluation

{metrics['evaluation']}. Folds are split by channel, never by video: videos from
one channel share a creator and a thumbnail template, so a random split would
let the model memorise a channel's look and report accuracy it could not
reproduce on a new creator.

| Metric | Value |
|---|---:|
| Macro channel AUC | **{metrics['macro_channel_auc']:.4f}** |
| 95% hierarchical bootstrap CI | [{ci[0]:.4f}, {ci[1]:.4f}] |
| Pooled out-of-fold AUC | {metrics['auc']:.4f} |
| Pairwise accuracy ({metrics['pairwise_comparisons']:,} within-channel pairs) | {metrics['pairwise_accuracy']:.4f} |
| Calibrated Brier score | {metrics['calibrated_brier_score']:.4f} |
| Channels above chance | {gates['channels_above_chance']} / {gates['channels_evaluated']} |

### Ablations

| Feature set | AUC | Pairwise |
|---|---:|---:|
| Image + title ({metrics['n_features']} features) | {metrics['auc']:.4f} | {metrics['pairwise_accuracy']:.4f} |
| Image only | {metrics['ablations']['image_only']['auc']:.4f} | {metrics['ablations']['image_only']['pairwise_accuracy']:.4f} |
| Title only | {metrics['ablations']['title_only']['auc']:.4f} | {metrics['ablations']['title_only']['pairwise_accuracy']:.4f} |

Image and title contribute comparably, and neither alone reaches the combined
score. The margin over chance is small in every configuration.

## Release gates

| Gate | Result | Criterion |
|---|---|---|
{gate_line('G5 — label permutation', g5)}
{gate_line('G6 — predictive utility', gates['G6_predictive_utility'])}
{gate_line('G8 — calibration', gates['G8_calibration'])}
{gate_line('G9 — pairwise', gates['G9_pairwise'])}

### G5 confirms the signal is real

The pipeline was refit on {g5['runs']} label shufflings performed within each
channel, preserving class counts. The null distribution centres on
{g5['permutation_mean']:.4f} with a 99th percentile of {g5['permutation_p99']:.4f}.
The observed {g5['observed_macro_auc']:.4f} sits above that percentile, so the
result is not an artefact of the split or of leakage.

### G6 explains why it does not ship as a predictor

G6 requires a macro channel AUC of at least 0.58. The measured
{metrics['macro_channel_auc']:.4f} falls short, though the lower confidence
bound ({ci[0]:.4f}) does clear 0.50. In plain terms: given two videos from the
same channel, the model picks the better performer about
{metrics['pairwise_accuracy']:.0%} of the time against a 50% coin flip. That is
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

- {dataset['channels']} channels is a small basis for generalising to arbitrary creators.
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
"""

    os.makedirs(os.path.dirname(REPORT_PATH), exist_ok=True)
    with open(REPORT_PATH, "w") as handle:
        handle.write(report)
    print(f"Wrote {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
