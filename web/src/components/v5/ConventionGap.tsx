'use client';

import React from 'react';
import { Type } from 'lucide-react';
import type { V5ConventionGap } from '../../lib/api';

/**
 * "Does the image match its own title?"
 *
 * Each row shows what titles like this one usually carry (hollow marker) and
 * what this thumbnail actually has (filled marker). Descriptive only: we never
 * tell the creator which direction to move, because we have no evidence that
 * matching convention performs better.
 */
export function ConventionGap({ gap }: { gap: V5ConventionGap | null }) {
  if (!gap?.available) {
    return (
      <section className="v5-gap-section" aria-labelledby="convention-gap-title">
        <div className="v5-section-heading">
          <div>
            <span className="eyebrow">Against your title</span>
            <h2 id="convention-gap-title">Title comparison unavailable</h2>
          </div>
        </div>
        <p>
          The image-and-title check did not finish, so we cannot compare this
          thumbnail with titles like yours yet.
        </p>
      </section>
    );
  }

  if (!gap.rows?.length) {
    return (
      <section className="v5-gap-section" aria-labelledby="convention-gap-title">
        <div className="v5-section-heading">
          <div>
            <span className="eyebrow">Against your title</span>
            <h2 id="convention-gap-title">No clear difference found</h2>
          </div>
        </div>
        <p>
          Across the patterns this check can reliably compare, your thumbnail
          is close to what titles like yours usually carry.
        </p>
      </section>
    );
  }

  return (
    <section className="v5-gap-section" aria-labelledby="convention-gap-title">
      <div className="v5-section-heading">
        <div>
          <span className="eyebrow">Against your title</span>
          <h2 id="convention-gap-title">Where this differs from titles like yours</h2>
        </div>
        <p>
          We looked at what thumbnails usually carry when the title reads like
          this one. These are differences, not mistakes.
        </p>
      </div>

      <ul className="v5-gap-rows">
        {gap.rows.map((row) => (
          <li key={row.measurement} className={`v5-gap-row direction-${row.direction}`}>
            <div className="v5-gap-copy">
              <Type aria-hidden="true" size={16} />
              <p>{row.sentence}</p>
            </div>
            <div
              className="v5-gap-rail"
              role="img"
              aria-label={`${row.label}: usual level marked with a hollow dot, yours marked with a filled dot, ${row.direction} than usual.`}
            >
              <span className="v5-gap-line" aria-hidden="true" />
              <span
                className={`v5-gap-expected ${row.direction === 'more' ? 'at-start' : 'at-end'}`}
                aria-hidden="true"
              >
                ○
              </span>
              <span
                className={`v5-gap-actual ${row.direction === 'more' ? 'at-end' : 'at-start'}`}
                aria-hidden="true"
              >
                ●
              </span>
            </div>
          </li>
        ))}
      </ul>

      <p className="v5-gap-note">
        Usual is not the same as better. This tells you where your thumbnail
        departs from the pattern, not whether it should.
      </p>
    </section>
  );
}
