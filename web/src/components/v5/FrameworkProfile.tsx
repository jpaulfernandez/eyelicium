'use client';

import React from 'react';
import { AlertTriangle, Check, Minus } from 'lucide-react';
import type { V5Framework, V5FrameworkCriterion } from '../../lib/api';

function bandLabel(band: V5FrameworkCriterion['band']): string {
  if (band === 'strong') return 'Strong range';
  if (band === 'mixed') return 'Typical range';
  if (band === 'needs_attention') return 'Needs review';
  return 'Incomplete';
}

function BandIcon({ band }: { band: V5FrameworkCriterion['band'] }) {
  if (band === 'strong') return <Check aria-hidden="true" size={14} />;
  if (band === 'needs_attention') return <AlertTriangle aria-hidden="true" size={14} />;
  return <Minus aria-hidden="true" size={14} />;
}

function markerPosition(value: number | null): string {
  return `${Math.max(0, Math.min(100, value ?? 0))}%`;
}

function CriterionTrack({ criterion }: { criterion: V5FrameworkCriterion }) {
  const { q1, q3, median } = criterion.reference;
  const hasReference = q1 !== null && q3 !== null && median !== null;

  return (
    <div
      className="v5-reference-track"
      role="img"
      aria-label={criterion.text_description}
    >
      <span className="v5-track-base" aria-hidden="true" />
      {hasReference && (
        <>
          <span
            className="v5-track-typical"
            style={{ left: markerPosition(q1), width: `${Math.max(0, q3 - q1)}%` }}
            aria-hidden="true"
          />
          <span
            className="v5-track-strong"
            style={{ left: markerPosition(q3), width: `${Math.max(0, 100 - q3)}%` }}
            aria-hidden="true"
          />
          <span
            className="v5-track-median"
            style={{ left: markerPosition(median) }}
            aria-hidden="true"
          />
        </>
      )}
      {criterion.score !== null && (
        <span
          className="v5-track-candidate"
          style={{ left: markerPosition(criterion.score) }}
          aria-hidden="true"
        />
      )}
    </div>
  );
}

function CriterionDisclosure({ criterion }: { criterion: V5FrameworkCriterion }) {
  return (
    <div className="v5-criterion-disclosure">
      <p>
        <strong>Declared weight:</strong>{' '}
        {(criterion.declared_weight * 100).toFixed(0)}%
      </p>
      <p>
        <strong>Formula:</strong> <code>{criterion.formula}</code>
      </p>
      <p>
        <strong>Evidence:</strong> {criterion.evidence_type}
      </p>
      <div
        className="table-scroll"
        tabIndex={0}
        aria-label={`${criterion.label} measured inputs`}
      >
        <table className="data-table compact-table">
          <thead>
            <tr>
              <th scope="col">Input</th>
              <th scope="col">Measured</th>
              <th scope="col">Framework percentile</th>
            </tr>
          </thead>
          <tbody>
            {criterion.measured_inputs.map((input) => (
              <tr key={input.key}>
                <td><code>{input.key}</code></td>
                <td className="text-data">
                  {input.raw_value === null
                    ? input.reason ?? 'Unavailable'
                    : input.raw_value.toFixed(3)}
                </td>
                <td className="text-data">
                  {input.signed_percentile === null
                    ? 'Withheld'
                    : input.signed_percentile.toFixed(1)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="data-note">References: {criterion.sources.join(' · ')}</p>
    </div>
  );
}

export function FrameworkProfile({
  framework,
  activeCriterion,
  onSelectCriterion,
}: {
  framework: V5Framework;
  activeCriterion: string;
  onSelectCriterion: (criterion: string) => void;
}) {
  return (
    <section className="v5-profile-section" aria-labelledby="scoring-profile-title">
      <div className="v5-section-heading">
        <div>
          <span className="eyebrow">Framework position</span>
          <h2 id="scoring-profile-title">Your scoring profile</h2>
        </div>
        <p>
          Aligned tracks show your result, the reference median, and the stronger range.
          The tracks show fixed-rubric position, not a probability of success.
        </p>
      </div>

      <div className="v5-track-legend" aria-label="Scoring profile legend">
        <span><i className="legend-candidate" />Your thumbnail</span>
        <span><i className="legend-median" />Reference median</span>
        <span><i className="legend-typical" />Typical range</span>
        <span><i className="legend-strong" />Stronger range</span>
      </div>

      <div className="v5-criterion-list">
        {framework.criteria.map((criterion) => (
          <details
            className={`v5-criterion-row${
              activeCriterion === criterion.key ? ' is-active' : ''
            }`}
            id={`criterion-${criterion.key}`}
            key={criterion.key}
          >
            <summary onClick={() => onSelectCriterion(criterion.key)}>
              <div className="v5-criterion-copy">
                <strong>{criterion.label}</strong>
                <span>{criterion.status}</span>
              </div>
              <CriterionTrack criterion={criterion} />
              <div className="v5-criterion-value">
                <strong className="text-data">
                  {criterion.score === null ? 'Unavailable' : criterion.score.toFixed(0)}
                </strong>
                <span>{Math.round(criterion.coverage * 100)}% measured</span>
              </div>
              <span className={`band band-${criterion.band ?? 'unknown'}`}>
                <BandIcon band={criterion.band} />
                {bandLabel(criterion.band)}
              </span>
            </summary>
            <CriterionDisclosure criterion={criterion} />
          </details>
        ))}
      </div>
    </section>
  );
}
