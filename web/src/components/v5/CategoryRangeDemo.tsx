'use client';

import React, { useMemo, useState } from 'react';
import type { CategoryRange } from '../../lib/v5Artifacts';

function clamp(value: number): number {
  return Math.max(0, Math.min(100, value));
}

export function CategoryRangeDemo({ ranges }: { ranges: CategoryRange[] }) {
  const [selected, setSelected] = useState(ranges[0]?.key ?? '');
  const current = useMemo(
    () => ranges.find((range) => range.key === selected) ?? ranges[0],
    [ranges, selected],
  );
  if (!current) return null;

  const candidate = 55;
  const contextualLabel =
    candidate >= current.q3
      ? 'stronger range'
      : candidate < current.q1
        ? 'needs-review range'
        : 'typical range';

  return (
    <figure className="v5-category-demo">
      <div className="v5-demo-controls" role="group" aria-label="Example category reference">
        {ranges.map((range) => (
          <button
            type="button"
            key={range.key}
            aria-pressed={current.key === range.key}
            onClick={() => setSelected(range.key)}
          >
            {range.label}
          </button>
        ))}
      </div>
      <div className="v5-demo-readout" aria-live="polite">
        <div
          className="v5-demo-track"
          role="img"
          aria-label={`A hypothetical framework score of ${candidate} is in the ${contextualLabel} for ${current.label}. The category median is ${current.median.toFixed(1)}.`}
        >
          <span className="demo-base" aria-hidden="true" />
          <span
            className="demo-typical"
            style={{
              left: `${clamp(current.q1)}%`,
              width: `${Math.max(0, current.q3 - current.q1)}%`,
            }}
            aria-hidden="true"
          />
          <span
            className="demo-strong"
            style={{
              left: `${clamp(current.q3)}%`,
              width: `${Math.max(0, 100 - current.q3)}%`,
            }}
            aria-hidden="true"
          />
          <span
            className="demo-median"
            style={{ left: `${clamp(current.median)}%` }}
            aria-hidden="true"
          />
          <span
            className="demo-candidate"
            style={{ left: `${candidate}%` }}
            aria-hidden="true"
          />
        </div>
        <div>
          <strong>Same hypothetical measurement: {candidate}</strong>
          <span>
            {current.label}: {contextualLabel}, median {current.median.toFixed(1)}
          </span>
          <small>
            {current.rows.toLocaleString()} measured thumbnails ·{' '}
            {current.channels.toLocaleString()} channels
          </small>
        </div>
      </div>
      <figcaption>
        Category changes the comparison range, not the underlying image measurement.
        This example does not prescribe one style for either category.
      </figcaption>
    </figure>
  );
}
