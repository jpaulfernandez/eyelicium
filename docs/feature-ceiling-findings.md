# The feature ceiling — 2026-07-26

Four zero-quota experiments run against the sealed run
(`trained_at` 2026-07-26T07:57:55Z, macro channel AUC 0.5486, G6 bar 0.58).
All four were meant to raise AUC. None did, and the *way* they failed is the
useful result: it locates the ceiling in the feature set rather than in the
model or the parameterisation — and then shows that new measurements do not
move it either.

It also closes the open thread this project has been carrying.

---

## TL;DR

| Question | Answer |
|---|---|
| Are the hyperparameters stale at 53x the corpus size? | **No.** Flat across a 2,500x range of `C`; added capacity actively hurts. |
| Is there nonlinear or interaction structure left in the 34 features? | **No.** Degree-2 interactions score 0.5274; bigger trees degrade monotonically. |
| Does channel-relative reparameterisation help? | **Marginally and not significantly.** +0.0041, CI95 −0.0031 to +0.0113. |
| Do 24 new structural measurements help? | **No.** −0.0013 against a pre-registered +0.015 bar. |
| Is the label reading a clock instead of packaging? | **No.** Upload order alone scores 0.5053. The temporal-artifact worry is resolved. |
| Does the model work better on some channels? | **Yes.** Channels whose thumbnails vary score +0.0288 higher, CI excluding zero. |

Best result anywhere: **0.5553** (96 features, not significant), still **0.025 short of G6**.

**The pre-registered decision rule was not met. The recommendation is to stop
pursuing G6 through feature engineering.**

---

## Experiment 1 — hyperparameter sweep

`scripts/diagnose_hyperparameters.py` → `artifacts/diagnostics/hyperparameter-sweep.json`

The shipped `LogisticRegression(C=0.25)` and the tiny LightGBM were tuned when
the corpus was a few hundred videos. It is now 42,488. The expectation was that
they were leaving capacity unused.

```
configuration                                  macro  pooled
logistic C=0.25 (SHIPPED)                     0.5486  0.5451
logistic C=0.01                               0.5489  0.5451
logistic C=25.0                               0.5485  0.5451
logistic C=1.0 + degree-2 interactions        0.5274  0.5255
lightgbm leaves=7 depth=3 n=180 (SHIPPED)     0.5439  0.5410
lightgbm leaves=31 depth=-1 n=400             0.5385  0.5354
lightgbm leaves=63 depth=-1 n=800 lr=0.02     0.5327  0.5316
lightgbm leaves=127 depth=-1 n=1200 lr=0.02   0.5286  0.5274
```

**Regularisation is not binding.** `C` from 0.01 to 25 — a 2,500x range — moves
macro AUC by 0.0004. The shipped value was never the constraint.

**Capacity is anti-correlated with performance.** LightGBM degrades
monotonically as it grows, and all-pairs degree-2 interactions cost 0.021.
Because folds are grouped by channel, extra capacity is spent memorising the
training channels' quirks and does not transfer to unseen creators.

The reference arm reproduced the sealed 0.5486 exactly, so these deltas are
measured against the published number and not a re-derivation of it.

---

## Experiment 2 — channel-relative distinctiveness

`scripts/diagnose_distinctiveness.py` → `artifacts/diagnostics/distinctiveness.json`

The premise: the label is a within-channel median split, so a feature that
barely moves inside a channel cannot discriminate. All 34 features are absolute
measurements. The relative version — how far this thumbnail sits from what the
channel usually does — is the parameterisation the label implies.

Centroids are **causal**: built only from uploads published before the video in
question, over a trailing window of 20, requiring at least 5 prior uploads.
That keeps 40,423 of 42,488 rows (95.1%), and every arm is scored on that same
subset so the deltas are paired.

```
arm                                            macro  pooled  feat
A. baseline 34 absolute (same subset)         0.5486  0.5441    34
B. absolute + 4 scalar distinctiveness        0.5506  0.5475    38
C. 34 trailing-relative only (causal)         0.5517  0.5549    34
D. absolute + trailing-relative (causal)      0.5527  0.5538    68
E. 34 full-channel-relative (NON-causal)      0.5532  0.5571    34
F. absolute + full-channel-relative (NON-causal) 0.5523 0.5551  68
```

**The gain is real in direction but not in significance.** All three causal
relative arms improve on baseline, which is weak corroboration. But the paired
bootstrap — resampling the same channels for both arms, which is far more
powerful than comparing two overlapping marginal CIs — gives:

```
D - A:  +0.0041   CI95  -0.0031 to +0.0113   (includes zero)
```

So: not proven absent, but not established either. With 413 channels the test
cannot resolve an effect this small. Treat +0.004 as an upper-ish estimate of
what this family is worth, not as a banked gain.

### The starvation premise was half right

Measured as the ratio of mean per-channel std to overall std:

| block | median ratio |
|---|---|
| image features (23) | 0.772 |
| title features (11) | 0.646 |

Most template-locked: `title_emoji_count` 0.404, `title_allcaps_words` 0.502,
`title_caps_ratio` 0.514, `bright_pixel_frac` 0.564, `title_has_exclamation` 0.584.

Image features keep ~77% of their spread inside a channel, so they are **not**
starved — the hypothesis that templated channels collapse image variance does
not hold. Title features are the ones that are genuinely template-locked, and
that mechanically explains an already-published number: the `title_only`
ablation scores 0.5262 and adding titles to images buys only ~0.004. Creators
reuse title formulas far more rigidly than they reuse thumbnail composition.

---

## The temporal-artifact question is closed

`docs/next-collection-run.md` named this the main open thread: if per-channel
AUC tracks within-channel style drift over time, the label is reading a clock
rather than packaging. Two independent probes say it is not.

**Probe 1 — does seeing the future help?** A non-causal centroid built from the
channel's whole history (including uploads after the video) would let a model
locate each video on a drift trajectory. Paired against the best causal arm:

```
non-causal - causal:  +0.0006   CI95  -0.0045 to +0.0067   (includes zero)
```

No advantage. There is no drift trajectory to exploit.

**Probe 2 — can upload order predict the label by itself?** Labels are residuals
of `log1p(views) ~ log1p(age)` fitted per channel. If that regression left age
structure behind, recency alone would separate the classes:

```
upload_position   macro channel AUC 0.5053
age_days          macro channel AUC 0.5053
```

0.5053 against a 0.5 baseline. (The two are the same test — within a channel,
rank of age is the reverse rank of upload position, and channel AUC is
rank-based — so this is one result reported two ways, not two confirmations.)

**Conclusion: the age regression in `model/labels.py` is doing its job.** The
0.5486 is weak, but it is weak signal about packaging, not an artefact of time.
That is worth more than the AUC experiments, and it cost no quota.

---

## Experiment 3 — 24 structural measurements

`scripts/extract_structural.py`, `scripts/diagnose_structural.py` →
`artifacts/diagnostics/structural.json`

Experiments 1 and 2 showed the existing features were saturated, which pointed
at genuinely new measurements as the only remaining path. This is that path:
`src/thumbnail_signal/features/structural.py` adds 24 relational features —
saliency structure, figure-ground separation, boundary concentration, feed-size
legibility, clutter, plus real face detection (YuNet) and text detection
(PPOCR DB) replacing the skin-chroma and MSER proxies. Extraction over 42,488
thumbnails took 41 minutes and produced zero decode failures and zero
zero-variance features.

**The decision rule was written into the script before the result existed:**
delta ≥ +0.015 with a paired CI excluding zero. Two earlier predictions in this
project were wrong in the optimistic direction, and a threshold chosen after
seeing the number is not a threshold.

```
arm                                              macro  pooled  feat
A. baseline 34 (reference)                      0.5486  0.5451    34
B. structural only (24)                         0.5420  0.5405    24
C. Tier-1 structural only                       0.5377  0.5373    15
D. Tier-2 detector only                         0.5288  0.5283     9
E. baseline + structural                        0.5471  0.5449    58

paired delta E - A:  -0.0013   CI95 -0.0075 to +0.0046   (includes zero)
```

**RULE NOT MET.** Adding the structural block makes the model very slightly
worse. Combining everything built across all three experiments — 96 features —
reaches 0.5553, a paired +0.0067 whose CI (−0.0021 to +0.0157) still includes
zero, and which is still 0.025 short of the bar.

The detector block is the weakest arm in the entire investigation at 0.5288,
which is worth noting given it was the part that required external model
weights.

---

## What this means for the roadmap

Three independent routes were tried and all three are closed:

1. **More model capacity** — fails, and degrades monotonically.
2. **Better parameterisation of the same inputs** — +0.004, not significant.
3. **Genuinely new measurements** — −0.001 against a pre-registered +0.015 bar.

Route 3 is the one that settles it. The first two could be dismissed as
rearranging information the features already held; the structural block adds
measurements of properties nothing in the original 34 could express, including
the single principle the attention literature rates highest. It did not help.

**The honest conclusion is that macro channel AUC ≈ 0.55 is the ceiling for
thumbnail pixels against a within-channel view-residual label, and that G6 will
not fall to feature engineering.**

The remaining hypothesis is that the ceiling is the *label*, not the features.
A view residual is driven by topic demand, algorithmic seeding, title, and
thumbnail together, and the research literature is consistent that only A/B
tests isolate the thumbnail. Nothing in the feature pipeline addresses that, and
no cheap experiment tests it.

**The measurement-style product is unaffected** — it reports observations rather
than predictions and never depended on G6. `structural.py` was built for the
model and the model rejected it, but the measurements themselves are exactly
what that product reports, and they are now computed and validated over the
whole corpus.

See `docs/research-framework-replication.md` for what the structural
measurements say about the design principles they were built from. The short
version is that they largely do not replicate, which is itself a result.

### Do not repeat

- Hyperparameter tuning on the current feature set. Closed, twice over.
- Generic interaction expansion (poly, deep trees). Closed.
- Adding more handcrafted visual features. Closed by experiment 3 — this is the
  strongest of the three closures.
- Another collection run to chase 0.58. Already ruled out in
  `docs/next-collection-run.md`; nothing here changes that.

### Where the model does work

`scripts/diagnose_channel_segments.py` → `artifacts/diagnostics/channel-segments.json`

Per-channel AUC is not uniform, and the variable that explains it is mechanical:

```
by how much a channel's thumbnails vary
  low  (n=137)  0.5353    CI 0.5166-0.5542
  mid  (n=137)  0.5461    CI 0.5232-0.5694
  high (n=139)  0.5642    CI 0.5380-0.5896
  high - low:  +0.0288    CI95 +0.0012 to +0.0559  (excludes zero)
```

Under a within-channel median split, a locked template means the winners and
losers look alike and there is nothing to discriminate. This is the only
statistically significant effect found across the whole investigation, and it
gives the product an honest scope: the analysis says more when a channel's
thumbnails actually differ from each other.

Two methodological notes that changed conclusions here:

- The **marginal intervals overlap**, which reads as "not significant" — but
  that test is conservative for independent groups. The CI on the *difference*
  excludes zero. Comparing two marginal CIs would have buried a real finding.
- The provenance tag showed `finance_business` at 0.5995, which literally
  satisfies G6. It does not survive selection correction: shuffling the labels
  and taking the maximum across the same 9 group sizes gives a null max
  averaging **0.5800**, so p = 0.074. The best of nine noisy segments lands near
  0.58 by chance. Channel size (−0.0185) and upload count (−0.0097) both include
  zero, consistent with earlier findings.

---

## Reproducing

Both scripts read the sealed artifacts, anchor to the sealed `trained_at`, and
write only to `artifacts/diagnostics/`. Neither touches `artifacts/models/` or
`artifacts/reports/`, so neither can move a number the web app publishes.

```bash
uv run python scripts/diagnose_hyperparameters.py
```

```bash
uv run python scripts/diagnose_distinctiveness.py
```

Both depend on `artifacts/diagnostics/feature-cache.npz`. `scripts/_diagnostic_data.py`
loads it and reconstructs each row's `video_id` and `published_at` by replaying
the labelling step, then **verifies** the reconstruction against the cached `y`
and `groups` element-for-element. A mismatch raises rather than returning, since
a silent misalignment would attach every result to the wrong video.
