# Testing the design principles against 42,488 thumbnails — 2026-07-26

The research synthesis behind this project ranks thumbnail design principles by
strength of evidence, drawing on attention research, Gestalt theory, and a
handful of corpus studies — the largest of which covered 16,215 thumbnails.

`src/thumbnail_signal/features/structural.py` was built to measure those
principles directly. Once every one of them is a number on 42,488 thumbnails,
they can be tested rather than cited.

This is what happened. Read the caveat first — it is not optional.

---

## The caveat that governs everything below

**This tests a narrower question than the research addresses, and the two are
easy to conflate.**

The design principles are about winning a click *in a feed*, against eleven
competing thumbnails, from a viewer who may not know the channel. The label here
is a **within-channel median split** of age-adjusted view residuals: it asks
whether a video out-drew *other uploads on its own channel*.

That construction deliberately holds constant almost everything the principles
are about — the competitive set, the audience, the subscriber base, the topic
area, the channel's established look. What remains is variation *within* one
creator's own output.

So a principle failing here does **not** mean it is false. It means it does not
govern within-channel variation. "One clear focal point beats a cluttered mess"
could be entirely true across creators while being useless for predicting which
of MrBeast's uploads outperformed his median.

A second caveat: these are **univariate** effects, all in the 0.50–0.54 range,
which is weak. And busier or more text-heavy thumbnails plausibly correlate with
bigger topics, series instalments, or more production effort — confounds this
design cannot separate from the pixels.

---

## Result: the highest-rated principle does not replicate

The synthesis rates **"one unambiguous focal point with stable figure-ground
separation"** as its single best-evidenced principle — Tier 1, item 1, described
as the strongest finding in the field.

Seven independent measurements bear on it. **All seven run in the opposite
direction.**

| Measurement | Univariate macro AUC | Direction that predicts *better* performance |
|---|---|---|
| `sal_gini` — concentration of saliency mass | 0.5345 | **lower** — attention more spread out |
| `fg_boundary_concentration` — contrast gathered at one edge | 0.5271 | **lower** — contrast spread across frame |
| `sal_blob_count` — number of competing focal regions | 0.5194 | **higher** — more competing regions |
| `sal_top_blob_frac` — size of the dominant region | 0.5169 | **lower** — no single dominant region |
| `sal_second_blob_ratio` — a second region rivalling the first | 0.5108 | **higher** — rivalry, not dominance |
| `fg_delta_lightness` — subject/background lightness gap | 0.5061 | **lower** — less separation |
| `fg_delta_e76` — subject/background colour distance | 0.5023 | **lower** — less separation |

Seven measurements agreeing on direction is not a coin landing the same way
seven times on noise; they are correlated measures of one underlying property,
so this is better read as one coherent finding than seven independent ones. But
the coherence is the point: there is no measurement anywhere in the block that
supports the focal-point prescription.

### The same pattern in adjacent principles

**"Legibility at 120px"** (Tier 1, item 2) — measured as how much structure
survives being shrunk to feed size:

| Measurement | AUC | Better when |
|---|---|---|
| `legibility_ssim_120` | 0.5426 | **lower** — does *not* survive the shrink |
| `legibility_edge_retention` | 0.5170 | **lower** — detail lost at feed size |

**"Too many competing elements"** (listed as a reliably fatal flaw) — measured as
compressibility and region count:

| Measurement | AUC | Better when |
|---|---|---|
| `clutter_jpeg_density` | 0.5405 | **higher** — busier, less compressible |
| `clutter_region_count` | 0.5253 | **higher** — more distinct regions |

For comparison, the strongest single feature among the *original* 34 is
`detail_energy` at 0.5394 — also a busyness measure, also pointing the same way.
This direction was already latent in the shipped model; the structural block
just made it legible.

### Faces do essentially nothing

The synthesis rates a human face carrying clear emotion as Tier 1, item 3 — "the
cheapest reliable attention-grab available," backed by the fusiform face area
and by gaze-tracking work.

With real detection (YuNet) rather than the old skin-chroma proxy:

| Measurement | AUC |
|---|---|
| `face_count` | **0.5004** |
| `face_confidence_max` | 0.5046 |
| `face_max_area_frac` | 0.5071 |
| `face_center_offset` | 0.5115 |

`face_count` at 0.5004 is indistinguishable from a coin flip. Whether a face is
present carries no information about which of a channel's uploads outperformed
its median. This is the clearest single null in the set, and it is the principle
the synthesis rates most confidently after focal point.

### What did point the way the research predicted

| Measurement | AUC | Reading |
|---|---|---|
| `textd_area_frac` | 0.5316 | more on-image text is better |
| `textd_max_height_frac` | 0.5298 | bigger text is better |
| `sal_centroid_offset` | 0.5260 | subject further from centre is better |

More and larger text is consistent with practitioner advice, though not with the
"3–5 words, minimal text" prescription. The centroid result mildly favours
off-centre placement over centre bias — but `sal_centroid_thirds_affinity` runs
the *other* way at 0.5059, so the data supports "not centred" rather than
"on a thirds intersection" specifically.

`textd_badge_collision` at 0.5071 is near chance, so overlapping the duration
badge shows no measurable penalty — surprising given it is a mechanical
occlusion, and a good candidate for the confounding explanation (thumbnails with
a lot of text are more likely to collide *and* more likely to be effortful).

---

## The coherent picture

Within a channel, the thumbnails that beat that channel's own median are
**busier, more detailed, more text-heavy, and less focally concentrated** than
the ones that underperform. That is close to the inverse of the synthesis's
Tier-1 prescription.

The most likely reconciliation — untested, and worth stating as a hypothesis
rather than a conclusion — is that the principles describe how to win a *cold*
click from someone scrolling a feed, while within-channel variation is dominated
by returning viewers for whom the thumbnail signals *how much is in this video*.
Density reads as substance to an audience that has already decided it likes you.
The synthesis says something adjacent in its own caveats: established channels
are largely immune to thumbnail optimisation, and packaging cannot rescue a bad
topic.

---

## What this means for the product

The original plan was to encode the synthesis as a rubric and score thumbnails
against it. **That plan needs revising**, because scoring against principles this
corpus does not support would produce confident advice pointing the wrong way for
the one question the data can actually speak to.

What replaces it is more defensible and more interesting:

1. **Report measured percentiles, not rubric compliance.** "Your saliency is more
   concentrated than 88% of your channel's uploads" is a fact. "You score 72/100
   on focal clarity" is a claim this corpus contradicts.
2. **Show where the literature and the corpus disagree**, and say which question
   each is answering. That is a more honest artefact than either alone, and it is
   genuinely novel — 42,488 thumbnails is 2.6x the largest study cited.
3. **Never present these as causal.** Univariate, weak, confounded with effort and
   topic, and measured against a within-channel label.

---

## Reproducing

```bash
uv run python scripts/extract_structural.py
```

```bash
uv run python scripts/diagnose_structural.py
```

The first takes ~41 minutes and needs the detector weights in
`artifacts/detectors/`; the second is fast. Full per-feature table with
directions in `artifacts/diagnostics/structural.json` under
`univariate_structural`.

Detector weights are not bundled with OpenCV and were fetched from the OpenCV
Zoo:

```bash
curl -L -o artifacts/detectors/face_detection_yunet_2023mar.onnx https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx
```

```bash
curl -L -o artifacts/detectors/text_detection_en_ppocrv3_2023may.onnx https://github.com/opencv/opencv_zoo/raw/main/models/text_detection_ppocr/text_detection_en_ppocrv3_2023may.onnx
```

One implementation note: figure-ground colour distance uses **CIE76**
(Euclidean in L\*a\*b\*) rather than CIEDE2000. The comparison is between two
region means that are usually far apart, where CIEDE2000's corrections rarely
change the ordering but carry real implementation-bug risk. Lightness distance
is reported separately as `fg_delta_lightness`, since lightness contrast is what
survives the shrink to feed size.
