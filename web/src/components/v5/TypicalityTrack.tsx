'use client';

import React from 'react';
import type { V5Counts, V5Typicality } from '../../lib/api';

/**
 * A one-dimensional position with counts on either side.
 *
 * Counts rather than percentiles: "99 in 100 sit closer to the middle" is
 * readable, "1.3rd percentile" is not. State is carried by text and by marker
 * shape as well as colour, so the reading survives without colour.
 */
export function TypicalityTrack({
  counts,
  state,
  leftLabel,
  rightLabel,
  sentence,
  caption,
  emptyMessage = 'This comparison is unavailable.',
}: {
  counts: V5Counts | null;
  state: V5Typicality;
  leftLabel: string;
  rightLabel: string;
  sentence?: string | null;
  caption?: string;
  emptyMessage?: string;
}) {
  if (!counts) {
    return <p className="v5-track-empty">{emptyMessage}</p>;
  }

  const position = Math.max(0, Math.min(100, counts.percentile));
  const markerPosition = Math.max(2, Math.min(98, position));

  return (
    <div className={`v5-track state-${state}`}>
      {sentence && <p className="v5-track-sentence">{sentence}</p>}
      <div
        className="v5-track-rail"
        role="img"
        aria-label={`${sentence ?? caption ?? 'Position'} ${leftLabel} on the left, ${rightLabel} on the right.`}
      >
        <span className="v5-track-line" aria-hidden="true" />
        <span
          className={`v5-track-marker${
            markerPosition < 12
              ? ' is-near-left'
              : markerPosition > 88
                ? ' is-near-right'
                : ''
          }`}
          style={{ left: `${markerPosition}%` }}
          aria-hidden="true"
        >
          <small>Your thumbnail</small>
          <i />
        </span>
      </div>
      <div className="v5-track-ends">
        <span>
          {leftLabel}
          <small className="text-data">
            {counts.per_hundred_less_typical} in 100 sit further left
          </small>
        </span>
        <span>
          {rightLabel}
          <small className="text-data">
            {counts.per_hundred_more_typical} in 100 sit further right
          </small>
        </span>
      </div>
      {caption && <p className="v5-track-caption">{caption}</p>}
    </div>
  );
}
