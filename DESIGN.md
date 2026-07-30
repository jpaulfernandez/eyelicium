---
name: Eyelicium
description: An editorial thumbnail field study where the eye meets the lure
colors:
  ink: "oklch(22% 0.045 355)"
  paper: "oklch(98.5% 0.014 91)"
  canvas: "oklch(95.5% 0.028 91)"
  surface-muted: "oklch(91.5% 0.04 91)"
  wine: "oklch(45% 0.16 350)"
  wine-dark: "oklch(36% 0.14 350)"
  forest: "oklch(31% 0.09 150)"
  forest-deep: "oklch(24% 0.075 150)"
  yellow: "oklch(88% 0.16 101)"
  lavender: "oklch(86% 0.065 305)"
  sky: "oklch(88% 0.055 230)"
  rose: "oklch(84% 0.08 355)"
typography:
  display: "DM Serif Display, Georgia, serif"
  body: "Inter, system-ui, sans-serif"
  data: "JetBrains Mono, ui-monospace, monospace"
rounded:
  control: "12px"
  surface: "20px"
  pill: "999px"
---

# Design system: Eyelicium

## Creative direction

Eyelicium should feel like an editorial field notebook laid beside a bright
research instrument. The layout borrows the lively, ecological confidence of
Understory without copying its pages: warm cream, deep forest green, wine and
magenta, chartreuse yellow, oversized serif headlines, irregular color fields,
and direct explanatory diagrams.

The identity is part eye and part angler fish lure. The mark uses a curved lure,
a bright yellow light, and a simple eye. It should feel curious, not sinister.

## Color roles

- Wine is the primary action and Eyelicium signal.
- Forest green anchors large editorial surfaces and diagrams.
- Yellow marks the lure, focal attention, and the current thing to inspect.
- Lavender, sky, and rose distinguish evidence groups.
- Cream and warm paper keep image inspection neutral.
- Every status includes a word, shape, or pattern. Color is never the only cue.

Use OKLCH tokens. Do not use pure black or white, gradient text, glass panels,
neon-on-dark creator styling, or thick colored side borders.

## Type

- DM Serif Display is for page and section headlines.
- Inter is for instructions, controls, and explanations.
- JetBrains Mono is for measurements only.
- Headings use sentence case and compact line height.
- Long prose is capped near 68 characters per line.

## Layout

Pages use broad editorial sections rather than repeated card grids. A section
can change background color when the narrative changes, but the reading order
must stay obvious.

At 375 CSS pixels:

- no page-level horizontal scrolling;
- desktop and mobile previews stack;
- annotation controls stay at least 44 pixels high;
- diagrams simplify into one column;
- text remains readable without zooming.

## Main app

The root route opens with the Eyelicium premise and immediately offers one
thumbnail or two-thumbnail comparison. It is a working interface, not a
marketing landing page.

Primary navigation labels:

- Review a thumbnail
- What we found
- How we got here

## Report order

1. “How it will look on YouTube” with desktop and mobile mock feeds.
2. Human-choice attention result.
3. Design and perception checks.
4. Annotated thumbnail and visual dictionary.
5. Category context.
6. Optional own-channel comparison.

Study thumbnails around the upload come from the selected category. The mock
feed is context, not a live YouTube ranking or performance forecast.

## Annotated thumbnail

Annotations may show:

- saliency field;
- main focal area;
- detected text;
- detected faces;
- safe display area;
- duration badge area.

Labels sit inside the image near their evidence. A dictionary beside the image
defines each term and its limitation. In particular, saliency means a
pixel-based estimate of visual distinctiveness, not recorded eye tracking.

## Research pages

“What we found” is a brief data story. It moves from usable human choices to
position effects, visual associations, category recognition, and the weak
public-view result. Charts and diagrams lead; caveats sit beside the claim they
qualify.

“How we got here” replaces “Methodology” in navigation and page language. It
keeps an academic structure with simpler words: question, data, measures,
model, gate, choice study, results, app, next study.

## Motion

Motion is reserved for state changes, progress, and direct manipulation. Honor
`prefers-reduced-motion`. Decorative looping motion is not part of the system.

## Voice

Use short, precise sentences. Define technical terms on first use. Say “the
model found” only for measured outputs. Say “we think” for interpretation. Say
“we do not know” when CTR, causality, or external validity is unavailable.

Avoid “viral score,” “predicted views,” “guaranteed,” “industry standard,” and
other claims the study cannot support.
