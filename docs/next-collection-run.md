# Real-audience collection run — completed 2026-07-26

Supersedes the handoff note of the same name written earlier on 2026-07-26. That
note planned this run; this one records what it found. The plan's central
prediction turned out to be **wrong**, which is the most useful thing here.

---

## TL;DR

The collection ran. The dataset went from **7,381 videos / 67 channels** to
**42,488 videos / 413 channels**, and the new channels are real-audience: 99% of
them sit at or above 10,000 median views, against 58% of the old set.

Macro channel AUC moved **0.5564 → 0.5486**, and the 95% interval narrowed from
0.5254–0.5898 to **0.5354–0.5619**. G6 and G9 still fail; the product still ships
`DIAGNOSTIC_ONLY`.

**The small-channel effect did not survive.** Spearman rho between per-channel
AUC and log median views went from **−0.262 to −0.014**, and macro AUC is now
flat across every audience threshold instead of declining monotonically. The
previous note's core claim — that the published accuracy was carried by tiny
channels — is not supported on the larger population. See the caveat below
before treating that as settled.

---

## State as of 2026-07-26 (sealed run `trained_at` 2026-07-26T07:57:55Z)

| | before | after |
|---|---|---|
| Training set | 7,381 videos, 67 channels | **42,488 videos, 413 channels** |
| Collected pool | 9,846 videos, 84 channels | **55,074 videos, 432 channels** |
| Macro channel AUC | 0.5564 | **0.5486** |
| CI95 | 0.5254–0.5898 (width 0.064) | **0.5354–0.5619 (width 0.027)** |
| Channels above chance | 43 / 67 | 274 / 413 |
| ECE | — | 0.0011 |
| Release status | `DIAGNOSTIC_ONLY` | `DIAGNOSTIC_ONLY` |

```
G5_label_permutation     PASS   observed 0.5486 vs null p99 0.5071
G6_predictive_utility    FAIL   macro channel AUC >= 0.58 and lower 95% bound > 0.5
G8_calibration           PASS   ECE 0.0011, Brier 0.2483 vs prior 0.25
G9_pairwise              FAIL   macro pairwise AUC >= 0.58, lower bound > 0.5, ECE <= 0.1
```

The failure changed character. Before, 0.5564 with a lower bound of 0.5254 was
weak *and* imprecise. Now the lower bound is 0.5354, so the signal is
**definitively above chance and definitively nowhere near 0.58**. Six times the
channel count bought precision, not performance. The honest summary is that the
model reliably finds about 0.55, and 0.55 is not a product.

---

## What the audience diagnostic says now

`uv run python scripts/diagnose_audience_effect.py` (~15 min on first run after
a retrain, then cached; no API quota).

| min median views | channels | videos | macro AUC | CI95 | above chance |
|---|---|---|---|---|---|
| 0 (published) | 413 | 42,488 | **0.5486** | 0.5354–0.5619 | 274/413 |
| 1,000 | 399 | 41,261 | 0.5485 | 0.5355–0.5608 | 270/399 |
| 5,000 | 390 | 40,259 | 0.5481 | 0.5357–0.5614 | 259/390 |
| 10,000 | 380 | 39,381 | 0.5517 | 0.5387–0.5651 | 261/380 |

Spearman rho −0.014. Smallest third mean per-channel AUC 0.5505 (n=137),
largest third 0.5319 (n=137) — the direction is still faintly negative, but the
gap collapsed from 0.5844 vs 0.5194.

**The caveat that matters.** This run deliberately collected channels above
10,000 median views, so the threshold rows barely remove anything (413 → 380)
and cannot detect a size effect the way they did when the sweep ran 67 → 39.
The rho is computed over a **restricted range** of channel sizes, and range
restriction attenuates correlation on its own. So the correct reading is not
"the size effect was disproved" — it is:

- among real-audience channels, per-channel AUC does not meaningfully track size, and
- the original 0.5564 was inflated by sample composition, but by ~0.008, not by the
  ~0.045 the threshold sweep on the old set implied.

To actually test the original hypothesis you would need a set that spans micro
*and* large channels densely, which is the opposite of what this run built.

---

## Guardrails — one was load-bearing this run

Unchanged from the previous note, and worth reading there. Two notes from this run:

- **The stale-metric warning in `diagnose_audience_effect.py` fired and was
  correct.** After the retrain it silently reloaded a feature cache built for the
  old 7,381-row dataset and reported the *old* numbers against the *new* sealed
  metrics. The cache is now keyed on `trained_at` and re-extracts on mismatch
  (`scripts/diagnose_audience_effect.py:46`). Without that warning this note
  would have reported 0.5564 and rho −0.262 as if they were new findings.
- `write_dataset_shape.py` reconciled cleanly: collected 55,074 → with_stats
  55,073 → long_form 44,310 → aged 42,536 → channel_depth 42,488 → cached 42,488.

---

## What is now open

1. ~~**The temporal-artifact question is still unanswered**~~ — **ANSWERED
   2026-07-26: it is not a drift artefact.** Upload order alone scores macro
   channel AUC 0.5053, and a non-causal centroid that sees future uploads beats
   the causal one by +0.0006 (CI95 −0.0045 to +0.0067). The age regression in
   `model/labels.py` is doing its job. See `docs/feature-ceiling-findings.md`.
2. ~~**Whether 0.55 is a ceiling for these 34 features.**~~ — **ANSWERED
   2026-07-26: yes, it is saturated.** Logistic `C` across a 2,500x range moves
   macro AUC by 0.0004; added tree capacity and degree-2 interactions both make
   it *worse*; channel-relative reparameterisation buys +0.0041 (paired CI95
   −0.0031 to +0.0113, includes zero). Best result anywhere: 0.5527, still
   0.0273 short of G6. See `docs/feature-ceiling-findings.md`.
3. **`train_model.py:180` still strips `per_channel_auc`** before writing
   `gate-results.json`. Now that there are 413 channels instead of 67, a real
   per-channel distribution would be worth far more on the methodology page than
   the dot grid. Still a one-line change.

**Do not run another collection to chase 0.58.** Going 67 → 413 channels moved
the point estimate by −0.008. Nothing about that curve suggests more data
reaches the bar, and the previous note's warning about growing the set for its
own sake still stands.

---

## Quota mechanics (updated)

The previous note's quota section is still accurate. Costs measured this run:

- Discovery: 24 `search.list` calls at 100u = 2,400u → 1,177 unique new candidates.
- Cheap prefilter: `channels.list` on all candidates, 24u → 513 passed
  (≥25 uploads, ≥20,000 subs).
- Audience screen: 2u per channel (one playlist page + one statistics batch) →
  344 accepted at ≥10,000 median views. ~1,000u.
- Collection: ~4.5u per channel to reach 150 uploads, reusing the screen's
  sample. 1,539u for 344 channels.
- **Total ~6,000 of the 10,000 daily units.** Thumbnails cost nothing.

`type=video` discovery outperformed `type=channel` markedly — search ranks on
real viewership, so it surfaces channels that pass the audience screen at a much
higher rate.

---

## New scripts

| Path | What it is |
|---|---|
| `scripts/discover_channels.py` | Runbook steps 1–2: search discovery, cheap prefilter, audience screen. Writes `artifacts/data/candidate_channels.json`. |
| `scripts/collect_new_channels.py` | Runbook step 3: pulls uploads for screened channels and **appends** to the pool (unlike `deepen_channels.py`, which overwrites). Backs up both pool files first. |

Pool backups from this run: `artifacts/data/enriched_{videos,channels}.json.20260726T074832Z.bak`.
