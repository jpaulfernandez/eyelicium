'use client';

import React from 'react';
import { CheckCircle2, CircleAlert } from 'lucide-react';
import type {
  AttentionScoreResponse,
  V5AnalysisResponse,
  V5ChannelContext,
  V5FrameworkCriterion,
} from '../../lib/api';
import { V5_PLAIN_CHECK_LABELS } from '../../lib/v5';
import { AttentionReadiness } from '../attention/AttentionReadiness';
import { AnnotatedThumbnail } from '../AnnotatedThumbnail';
import { YouTubePreview } from '../YouTubePreview';
import { ChannelStrip } from './ChannelStrip';
import { TypicalityTrack } from './TypicalityTrack';

const GOOD_COPY: Record<string, string> = {
  small_screen_readability: 'The important parts stay readable at feed size.',
  visual_hierarchy: 'The thumbnail gives the eye a clear place to land.',
  subject_separation: 'The main subject separates clearly from the background.',
  controlled_clutter: 'The layout keeps competing details under control.',
  title_thumbnail_complementarity:
    'The image and title add useful information to each other.',
  emotional_visual_hook: 'The image creates a clear visual moment.',
  category_fit: 'The visual language feels familiar for the selected category.',
};

const IMPROVE_COPY: Record<string, string> = {
  small_screen_readability: 'Some important detail may disappear at feed size.',
  visual_hierarchy: 'Too many areas may be competing for the first glance.',
  subject_separation: 'The main subject could stand further apart from the background.',
  controlled_clutter: 'The image may feel busy when it appears small.',
  title_thumbnail_complementarity:
    'The picture and title could work together more clearly.',
  emotional_visual_hook: 'The image could communicate a more specific moment.',
  category_fit: 'The look is less familiar for the selected category.',
};

function checkLabel(check: V5FrameworkCriterion) {
  return V5_PLAIN_CHECK_LABELS[check.key] ?? check.label;
}

function rubricHeadline(score: number | null) {
  if (score === null) return 'We completed part of your design review.';
  if (score >= 75) return 'Hooray! Your thumbnail looks strong on our design checks.';
  if (score >= 55) return 'Nice! Your thumbnail has a good design foundation.';
  return 'A few design choices are holding this thumbnail back.';
}

function rubricSummary(score: number | null) {
  if (score === null) {
    return 'Use the completed checks below to see what is working and what to revisit.';
  }
  if (score >= 75) {
    return 'Most of the visual basics are working well. Keep the strengths and polish the few weaker areas.';
  }
  if (score >= 55) {
    return 'Several things are working already. Focus your next revision on the weaker checks below.';
  }
  return 'Start with the weakest two or three checks. One focused revision can make the thumbnail much clearer.';
}

function categoryMessage(
  label: string,
  percentile: number | null,
  comparison: 'visual_fit' | 'design_result',
) {
  if (label === 'General or not sure') {
    return {
      headline: 'Your thumbnail fits within a broad mix of YouTube styles.',
      context: 'Choose a category later if you want a more focused comparison.',
    };
  }
  if (percentile === null) {
    return {
      headline: `We could not finish the ${label} category check.`,
      context: 'You can still use the attention and design results above.',
    };
  }
  if (comparison === 'design_result') {
    if (percentile >= 67) {
      return {
        headline: `Your design result sits above most ${label} thumbnails.`,
        context: `The fixed design checks scored more strongly than most thumbnails in this reference.`,
      };
    }
    if (percentile <= 33) {
      return {
        headline: `Your design result sits below most ${label} thumbnails.`,
        context: `The fixed design checks found more room to improve than in most thumbnails in this reference.`,
      };
    }
    return {
      headline: `Your design result sits near the middle for ${label}.`,
      context: `The fixed design checks landed around the usual range for this reference.`,
    };
  }
  if (percentile >= 67) {
    return {
      headline: `Your thumbnail looks at home in ${label}.`,
      context: `Its visual patterns should feel familiar beside other ${label} videos.`,
    };
  }
  if (percentile <= 33) {
    return {
      headline: `Your thumbnail takes a different direction from most ${label} videos.`,
      context: 'Its visual patterns are less common in the category.',
    };
  }
  return {
    headline: `Your thumbnail balances familiar and distinctive cues for ${label}.`,
    context: `It should still read as ${label} without blending completely into the category.`,
  };
}

function RubricBars({ checks }: { checks: V5FrameworkCriterion[] }) {
  return (
    <ul className="rubric-result-bars" aria-label="Design and perception check results">
      {checks.map((check) => {
        const score =
          check.score === null ? null : Math.max(0, Math.min(100, check.score));
        const label = checkLabel(check);
        return (
          <li key={check.key}>
            <div>
              <span>{label}</span>
              <strong>{score === null ? 'Not checked' : Math.round(score)}</strong>
            </div>
            <span
              className="rubric-result-track"
              role="img"
              aria-label={
                score === null
                  ? `${label} was not checked`
                  : `${label} scored ${Math.round(score)} out of 100`
              }
            >
              <i style={{ width: `${score ?? 0}%` }} />
            </span>
          </li>
        );
      })}
    </ul>
  );
}

export function ScoreResult({
  result,
  previewUrl,
  channelContext = null,
  onLoadChannel,
  initialChannel = '',
  channelPending = false,
  channelError = null,
  attentionResult = null,
  attentionError = null,
  title,
  category,
}: {
  result: V5AnalysisResponse;
  previewUrl: string;
  channelContext?: V5ChannelContext | null;
  onLoadChannel?: (channel: string) => void;
  initialChannel?: string;
  channelPending?: boolean;
  channelError?: string | null;
  attentionResult?: AttentionScoreResponse | null;
  attentionError?: string | null;
  title: string;
  category: string;
}) {
  const checks = result.report.checks;
  const measuredChecks = checks
    .filter((check) => check.score !== null)
    .sort((left, right) => Number(right.score) - Number(left.score));
  const goodCount = Math.min(3, Math.ceil(measuredChecks.length / 2));
  const goodChecks = measuredChecks.slice(0, goodCount);
  const goodKeys = new Set(goodChecks.map((check) => check.key));
  const badChecks = [...measuredChecks]
    .reverse()
    .filter((check) => !goodKeys.has(check.key))
    .slice(0, 3);

  const qualityScore =
    result.framework.available && result.framework.score !== null
      ? result.framework.score
      : null;
  const categoryFit = result.report.category_fit;
  // A smaller category can still have a useful position even when the
  // experimental layer marks it as below its publication threshold. Keep that
  // creator-facing result instead of replacing the whole section with an error.
  const visualFitCounts = categoryFit?.counts ?? null;
  const usingVisualFit = visualFitCounts !== null;
  const categoryCounts =
    visualFitCounts ?? result.report.category_typicality.counts;
  const categoryLabel = usingVisualFit
    ? (categoryFit?.label ?? result.report.category_typicality.label)
    : result.report.category_typicality.label;
  const categoryState = usingVisualFit
    ? (categoryFit?.state ?? 'unknown')
    : result.report.category_typicality.state;
  const categoryCopy = categoryMessage(
    categoryLabel,
    categoryCounts?.percentile ?? null,
    usingVisualFit ? 'visual_fit' : 'design_result',
  );
  const scoreFor = (key: string) =>
    checks.find((check) => check.key === key)?.score ?? null;
  const visualHierarchy = scoreFor('visual_hierarchy');
  const subjectSeparation = scoreFor('subject_separation');
  const readability = scoreFor('small_screen_readability');
  const annotationInsights = [
    {
      label: 'First landing zone',
      text:
        visualHierarchy === null
          ? 'We marked the strongest image region, but this check was incomplete.'
          : visualHierarchy >= 60
            ? 'The saliency map gathers around a recognizable first subject.'
            : 'Attention is spread across several regions, so the first glance may wander.',
    },
    {
      label: 'Subject edge',
      text:
        subjectSeparation === null
          ? 'Subject separation could not be fully measured.'
          : subjectSeparation >= 60
            ? 'The main subject keeps a noticeable boundary from its background.'
            : 'The subject and background share similar visual weight in places.',
    },
    {
      label: 'Feed-size read',
      text:
        readability === null
          ? 'The small-screen check was incomplete.'
          : readability >= 60
            ? 'The important structure survives when the thumbnail becomes small.'
            : 'Some detail is likely to merge or disappear at feed size.',
    },
  ];

  return (
    <div className="v5-results creator-report">
      <YouTubePreview
        src={previewUrl}
        title={title}
        category={category}
      />

      <AttentionReadiness result={attentionResult} error={attentionError} />

      <section
        className="creator-report-section rubric-report-section"
        aria-labelledby="rubric-report-title"
      >
        <header className="creator-report-heading">
          <span className="report-section-label">Design and perception checks</span>
          <h2 id="rubric-report-title">{rubricHeadline(qualityScore)}</h2>
          <p>{rubricSummary(qualityScore)}</p>
        </header>

        <div className="report-annotation-section">
          <div className="report-subheading">
            <div>
              <span>Annotated read</span>
              <h3>What the model found inside the frame</h3>
            </div>
            <p>
              Turn layers on and off to connect each score with the part of the
              thumbnail that produced it.
            </p>
          </div>
          <AnnotatedThumbnail
            src={previewUrl}
            alt="Your thumbnail with visual annotations"
            overlays={result.overlays}
            insights={annotationInsights}
          />
        </div>

        <div className="rubric-overview">
          <div className="rubric-score-summary">
            <div>
              <span>Overall design result</span>
              <strong>
                {qualityScore === null ? 'Partial review' : `${Math.round(qualityScore)} / 100`}
              </strong>
            </div>
            <span className="rubric-overall-track" aria-hidden="true">
              <i style={{ width: `${qualityScore ?? result.framework.coverage * 100}%` }} />
            </span>
            <p>
              {qualityScore === null
                ? 'The completed checks are shown below.'
                : 'This combines all seven design checks into one quick reading.'}
            </p>
          </div>
        </div>

        <div className="rubric-good-bad">
          <section aria-labelledby="rubric-good-title">
            <h3 id="rubric-good-title">
              <CheckCircle2 aria-hidden="true" size={20} />
              What&apos;s good
            </h3>
            <ul>
              {goodChecks.map((check) => (
                <li key={check.key}>
                  <strong>{checkLabel(check)}</strong>
                  <span>{GOOD_COPY[check.key] ?? 'This is one of the stronger areas.'}</span>
                </li>
              ))}
            </ul>
          </section>
          <section aria-labelledby="rubric-bad-title">
            <h3 id="rubric-bad-title">
              <CircleAlert aria-hidden="true" size={20} />
              What could be better
            </h3>
            {badChecks.length > 0 ? (
              <ul>
                {badChecks.map((check) => (
                  <li key={check.key}>
                    <strong>{checkLabel(check)}</strong>
                    <span>
                      {IMPROVE_COPY[check.key] ?? 'This is worth another look.'}
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p>No clear weak spot was found in the completed checks.</p>
            )}
          </section>
        </div>

        <div className="rubric-visualization">
          <div>
            <h3>All design checks</h3>
            <p>Longer bars mean the thumbnail scored more strongly on that check.</p>
          </div>
          <RubricBars checks={checks} />
        </div>
      </section>

      <section
        className="creator-report-section category-report-section"
        aria-labelledby="category-report-title"
      >
        <header className="creator-report-heading">
          <span className="report-section-label">Category check</span>
          <h2 id="category-report-title">{categoryCopy.headline}</h2>
          <p>{categoryCopy.context}</p>
        </header>

        {categoryCounts ? (
          <TypicalityTrack
            counts={categoryCounts}
            state={categoryState}
            leftLabel={usingVisualFit ? 'More unconventional' : 'Lower design result'}
            rightLabel={
              usingVisualFit
                ? `More familiar for ${categoryLabel}`
                : 'Higher design result'
            }
            caption={
              usingVisualFit
                ? `Further right means the visual patterns are more familiar for ${categoryLabel}.`
                : `Further right means a higher result on the fixed design checks.`
            }
          />
        ) : (
          <p className="v5-track-empty">The rest of your report is still ready to use.</p>
        )}
      </section>

      {onLoadChannel && (
        <ChannelStrip
          context={channelContext}
          onLoad={onLoadChannel}
          initialChannel={initialChannel}
          pending={channelPending}
          error={channelError}
          previewUrl={previewUrl}
        />
      )}
    </div>
  );
}
