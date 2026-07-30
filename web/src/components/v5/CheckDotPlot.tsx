'use client';

import React from 'react';
import type { V5FrameworkCriterion } from '../../lib/api';
import { V5_PLAIN_CHECK_LABELS } from '../../lib/v5';

/**
 * Seven criteria as a dot plot with reference bands.
 *
 * Deliberately not a radar chart: a radar's silhouette depends on the arbitrary
 * order of its spokes, its filled area scales with the square of the values so
 * it exaggerates differences, and seven labelled spokes are unreadable at
 * 375px. A row per criterion reads at any width and degrades to a plain list.
 */

function bandPosition(value: number | null | undefined) {
  if (value === null || value === undefined || !Number.isFinite(value)) return null;
  return Math.max(0, Math.min(100, value));
}

export function CheckDotPlot({
  checks,
  activeCriterion,
  onSelectCriterion,
}: {
  checks: V5FrameworkCriterion[];
  activeCriterion: string;
  onSelectCriterion: (key: string) => void;
}) {
  return (
    <section className="v5-checks" aria-labelledby="checks-title">
      <div className="v5-section-heading">
        <div>
          <span className="eyebrow">The seven checks</span>
          <h2 id="checks-title">What we measured, and how it compares</h2>
        </div>
        <p>
          The shaded band is where most thumbnails in your category fall. Your
          dot shows where this one sits.
        </p>
      </div>

      <ul className="v5-check-rows">
        {checks.map((check) => {
          const score = bandPosition(check.score);
          const q1 = bandPosition(check.reference?.q1);
          const q3 = bandPosition(check.reference?.q3);
          const median = bandPosition(check.reference?.median);
          const outside =
            score !== null && q1 !== null && q3 !== null && (score < q1 || score > q3);
          const label = V5_PLAIN_CHECK_LABELS[check.key] ?? check.label;
          const isActive = check.key === activeCriterion;

          return (
            <li key={check.key}>
              <button
                type="button"
                className={`v5-check-row${isActive ? ' is-active' : ''}${
                  outside ? ' is-outside' : ''
                }`}
                aria-pressed={isActive}
                onClick={() => onSelectCriterion(check.key)}
              >
                <span className="v5-check-label">{label}</span>
                <span
                  className="v5-check-rail"
                  role="img"
                  aria-label={
                    score === null
                      ? `${label}: not measured.`
                      : `${label}: ${outside ? 'outside' : 'inside'} the usual range for your category.`
                  }
                >
                  <span className="v5-check-line" aria-hidden="true" />
                  {q1 !== null && q3 !== null && (
                    <span
                      className="v5-check-band"
                      style={{ left: `${q1}%`, width: `${Math.max(1, q3 - q1)}%` }}
                      aria-hidden="true"
                    />
                  )}
                  {median !== null && (
                    <span
                      className="v5-check-median"
                      style={{ left: `${median}%` }}
                      aria-hidden="true"
                    />
                  )}
                  {score !== null && (
                    <span
                      className="v5-check-dot"
                      style={{ left: `${score}%` }}
                      aria-hidden="true"
                    >
                      {outside ? '◆' : '●'}
                    </span>
                  )}
                </span>
                <span className="v5-check-state">
                  {score === null ? 'Not measured' : outside ? 'Outside' : 'Usual'}
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
