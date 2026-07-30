# Where we stand — 26 July 2026

> **Archived.** This is a dated performance-research snapshot, not the current
> Eyelicium product summary.

> **Archived research snapshot.** This document records the performance-
> prediction investigation as it stood on 26 July 2026. The active product
> decision is now the performance-free V5 framework in `../v5.md`.

A plain-English account of what this project is trying to do, what has been
established, and what the options are now. Written after four experiments that
all came back negative, which turns out to be the most useful thing that has
happened to it.

For the technical detail behind every number here, see
[feature-ceiling-findings.md](../../feature-ceiling-findings.md) and
[research-framework-replication.md](../../research-framework-replication.md).

---

## The problem we are solving

You want to know whether a thumbnail is any good **before** you publish it.
Two things specifically:

1. Is this thumbnail better than my other option?
2. How does it compare to what actually works?

"Is this a good thumbnail" is not answerable in the abstract, so the project
asks something narrower that can actually be measured: **did this video beat the
other videos on its own channel?** Comparing a video only to its siblings
cancels out audience size, topic area, subscriber count, and how long it has
been live.

Then: **can we predict that from the picture alone?**

---

## Where we came from

**The first version made its numbers up.** Not a bug — the training step wrote
five hardcoded results without fitting anything, and channel discovery invented
768 channels that did not exist. The widely-quoted "69.5% accuracy" was a
literal constant in the source. See
[how-we-built-it.md](../../how-we-built-it.md) for the full account.

That was torn out and rebuilt. The honest answer came back at **about 55 out of
100**: show the model two videos from one channel, one that beat the channel
average and one that didn't, and it picks the winner ~55% of the time. A coin
flip gets 50.

The project had already committed, in writing, to not selling predictions below
**58**. It missed. So it ships in `DIAGNOSTIC_ONLY` mode — showing measured
history, refusing to score new thumbnails. That was the correct call.

Two rounds of "maybe it's fixable" followed:

- **Maybe it only works on tiny channels?** The set went from 67 channels to 413
  real-audience ones. The number barely moved (0.5564 → 0.5486). Six times the
  data bought *precision*, not performance.
- **Maybe the model is reading the calendar** rather than the packaging —
  detecting "old vs new style" instead of "good vs bad"? That was left open, and
  was the top item on the list.

---

## What today established

### The calendar worry is dead

Upload order, used alone as a predictor, scores **0.5053** against a 0.5 coin
flip. A version of the model allowed to see a channel's *future* uploads gains
+0.0006 (interval includes zero). There is no time trend to exploit.

Whatever the model found is genuinely about packaging. Weak, but real. **That
was the #1 open question and it is now closed.**

### Three attempts to make it stronger, all failed

| Attempt | Result |
|---|---|
| Retune the model for the larger dataset | Nothing. Regularisation strength across a 2,500x range moves the score by 0.0004. More capacity made it *worse* (0.5439 → 0.5286). |
| Rewrite features as "how different is this from your usual" | +0.0041, interval includes zero. |
| Build 24 new measurements — saliency, figure-ground, real face and text detection | **−0.0013.** The pass bar was **+0.015**, written into the script before the run. |

The pass/fail threshold was fixed in advance specifically so it could not be
moved afterwards. It was missed by a wide margin, in the wrong direction.

Three independent routes are now closed: more model power, better
parameterisation, genuinely new measurements. The third is the decisive one —
it added properties the original features could not express at all, including
the principle the attention literature rates highest, and it did not help.

### The research framework does not replicate

The 24 new measurements were built to test the design principles in the research
synthesis. Testing them on 42,488 thumbnails — **2.6x the largest study that
document cites** — produced this:

- **The top-rated principle** ("one clear focal point, subject separated from
  background") has seven measurements bearing on it. **All seven run backwards.**
  Busier, less focused thumbnails beat their channel's average.
- **Faces do nothing.** With real detection, "is a face present" scores
  **0.5004**. A coin flip. That principle is rated Tier-1.
- **Legibility-at-feed-size and "avoid clutter" also run backwards.**
- More and larger on-image text *does* help — consistent with practitioner
  advice, though not with the "3–5 words" prescription.

**The caveat that governs all of it:** our question is "did this beat your
*other* videos" — same audience, same channel, same subscribers. The research
principles are about winning a click from *a stranger scrolling a feed*. Those
are genuinely different questions. This does not prove the document wrong; it
shows those principles do not explain which of your own videos wins.

The plausible reconciliation: focal clarity wins cold clicks, density wins with
people who already like you, because density signals "there is a lot in this
one." Untested.

### One thing does work

The model performs meaningfully better on channels whose thumbnails **actually
vary**, and worse on channels running a locked template:

```
low variation  (n=137)   0.5353
mid variation  (n=137)   0.5461
high variation (n=139)   0.5642
difference:  +0.0288   CI95 +0.0012 to +0.0559  (excludes zero)
```

This is the only statistically solid effect found across the whole
investigation, and it makes obvious sense: if every thumbnail looks the same,
there is nothing to tell apart.

### One near-miss worth remembering

Finance channels scored **0.5995** — above the 0.58 bar. That looked like a
shippable finding: "this works for finance."

It was not. Shuffling the category labels at random and taking the best of the
same nine groups gives a maximum that averages **0.5800** by chance alone
(p = 0.074). It was noise wearing a suit. Without that check it would have
shipped as a real result.

---

## Why 58%, and should we settle for less?

**The spec states the threshold without justifying it.** §14.7 says
`macro channel AUC >= 0.58` and offers no derivation. It is a judgment call
written down in advance, not a derived quantity. The question is fair.

Three reasons lowering it is still the wrong move:

**1. We are not at 56%. We are at 54.9%.** The best result across every
experiment was 0.5553, and it was not statistically distinguishable from the
baseline.

**2. The average conceals something worse than a low average.** Per-channel
scores:

```
worst channel    0.212
p5               0.361
p25              0.477     <- below a coin flip
median           0.540
p75              0.610
p95              0.757
best channel     0.971

137 of 413 channels (33%) score BELOW 0.500
```

For a third of channels the model is **worse than guessing** — not weak,
inverted. And there is no way to tell in advance which third a given user falls
into. A tool that genuinely helps one user and actively misleads the next is not
a 55%-accurate tool; it is a coin flip about whether you get a useful tool.

**3. This project's history makes moving a bar dangerous.** The previous version
reported an accuracy figure that was typed in by hand. The entire rebuild was
about numbers tracing back to measurements. Moving a threshold after seeing that
you missed it is the same failure in politer clothing.

**It remains your call.** If the bar changes, it should change in the open with
the reasoning recorded — not by quietly editing 0.58 to 0.54.

**The better version of the instinct** is to narrow the *claim* rather than lower
the *bar*: predict only for channels where it demonstrably works. The
template-variation result gives a real handle on that. It needs proper
validation first — the finance near-miss is the cautionary tale — but it is a
more defensible path than a blanket claim at a lowered threshold.

---

## What we are testing the thumbnail against

**View counts. Not clicks.**

For each channel: take its videos, adjust views for age, split at the channel's
median. Top half "outperformed," bottom half "underperformed." Then ask whether
the thumbnail and title can predict which half.

**We do not have click-through rate.** CTR lives in YouTube Analytics and only
the channel owner can see it. It is not in the public API. Views are a stand-in.

That substitution is where much of the ceiling comes from. A thumbnail's job is
to win a **click**. Views come from recommendations the algorithm chose to
serve, search, the topic being something people wanted, subscribers who click
regardless of the image, notifications, external links, and luck. The thumbnail
touches some of that; it controls none of it.

What we are **not** comparing against:

- Not other channels — everything is within a single channel
- Not an "industry standard" — no such measured baseline exists
- Not clicks — views only

---

## What's next

The prediction product is not going to happen from this direction. Four
experiments, three independent approaches, all closed. Another round of feature
work will not reach 0.58.

The remaining explanation is that **the question is the limit, not the tools.**

### Option A — build the measurement product (recommended)

Drop prediction. Instead: upload a thumbnail, get told precisely how it differs
from your last 50 uploads and from your niche. *"Your subject is more focused
than 88% of your uploads; your text is larger than 70%."*

Those are **facts about the image**, not predictions, so they need no gate.
Everything required is already built and validated across the full corpus. This
can start now.

Two rules for it:

1. **Report measured percentiles, never rubric-compliance scores.** Scoring
   against principles this corpus contradicts would produce confident advice
   pointing the wrong way.
2. **Never use causal language.** The effects are weak, univariate, and
   confounded with production effort and topic size.

### Option B — publish what was found

There is a genuine, unusual result here: standard thumbnail advice does not
replicate on 42,488 thumbnails. Much of that advice traces back to marketing
blogs with no data behind it — something the research synthesis itself noticed.
We now have the data.

Best done as a byproduct of Option A: the comparison page *is* the interesting
artifact. Here is what the industry says, here is what 42,488 thumbnails say,
here is where they disagree, and here is which question each is answering.

### The one thing that would genuinely change the answer

**Real click-through data.** Your own channel's Analytics, or A/B tests through
YouTube's Test & Compare. That measures what the thumbnail actually does, rather
than an outcome it only partially influences. Everything in this document is
bounded by using views as a proxy for clicks.

### Do not do these

- More hyperparameter tuning — closed twice
- More handcrafted visual features — closed by the strongest experiment
- Generic interaction expansion — closed
- Another collection run to chase 0.58 — ruled out previously, unchanged
- Quietly lowering the gate

---

## The honest summary

You built an honest measuring instrument, and it is telling you that thumbnails
explain less about your own performance than the industry claims. Roughly a
third of the time it is worse than guessing, and the reason is that views are
mostly not about the thumbnail.

That is a real finding, not a failed project. The failure would have been the
first version — the one that reported 69.5% by typing it in.
