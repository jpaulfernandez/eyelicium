# Eyelicium FAQ

## What is Eyelicium?

Eyelicium is a school research project and thumbnail review app. It studies
what catches the eye in a YouTube feed and turns that evidence into practical
design feedback.

## Why is it called Eyelicium?

The name combines the eye with an angler fish lure. A thumbnail can work like a
small visual lure: it may stop a scroll before someone reads the full title.

## What makes a “good” thumbnail here?

A good thumbnail makes one honest visual promise quickly. Its main subject is
clear at feed size, important text is readable, competing details are
controlled, and the image adds something useful to the title.

## Does the score predict clicks, CTR, or views?

No. Public YouTube data does not reveal a video's thumbnail CTR. Topic,
audience, distribution, timing, title, and many other factors also affect
performance. Eyelicium is a design review, not a performance guarantee.

## What does the app measure?

It keeps several readings separate:

- human first-choice attention patterns;
- seven design and perception checks;
- visual category conventions;
- optional similarity to a channel's recent thumbnails.

## What is saliency?

Saliency is a pixel-based estimate of which areas stand out because of contrast,
color, or structure. It is not eye tracking and does not prove where every
viewer will look.

## What do the boxes and overlays mean?

They mark possible focal areas, detected text, detected faces, safe display
space, and the area where YouTube's duration badge may cover the image. The
visual dictionary beside the thumbnail explains each one.

## Why do I choose a category?

Categories give the review useful context. A technology thumbnail and a music
thumbnail often use different visual conventions. The category changes the
reference examples, not the fixed design checks.

## What data did the study use?

The project downloaded public YouTube thumbnails with public video category
and view information. The first-choice study produced 330 usable choices. The
app does not have private YouTube Studio analytics or public CTR data.

## Did you use unsupervised learning?

Not in the strict sense. The first pass had no performance labels: it measured
saliency, faces, text, image meaning, and fixed design rules. We then tested
supervised models with public performance labels and with human first-choice
labels.

## How well did the models work?

The category model identified the exact category 53.5% of the time and placed
the correct category in its top two 74.8% of the time. The public-view
regression explained almost none of the held-out variation, with R² of 0.003.
This is why the app treats category and visual feedback as context, not a view
prediction.

## Does Eyelicium save my uploaded thumbnail?

The main review processes the image for the request and does not add it to a
training library. See the app's Privacy page for the current handling details.

## Is Eyelicium affiliated with YouTube?

No. Eyelicium is an independent school project.

## How can this research improve?

The most useful next dataset pairs thumbnails with owner-approved impressions,
CTR, audience context, and A/B test results. If you can volunteer anonymized
YouTube Studio data, email
[jpaul.fernandez18@gmail.com](mailto:jpaul.fernandez18@gmail.com).
