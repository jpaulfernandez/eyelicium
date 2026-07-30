'use client';

import React from 'react';
import { AlertTriangle, Check, Minus } from 'lucide-react';
import { RubricBand, RubricCriterion, RubricResult } from '../lib/api';

function bandLabel(band: RubricBand): string {
  if (band === 'strong') return 'Strong by rubric';
  if (band === 'needs_attention') return 'Needs attention';
  if (band === 'mixed') return 'Mixed';
  return 'No channel quartile';
}

function BandIcon({ band }: { band: RubricBand }) {
  if (band === 'strong') return <Check aria-hidden="true" size={14} />;
  if (band === 'needs_attention') return <AlertTriangle aria-hidden="true" size={14} />;
  return <Minus aria-hidden="true" size={14} />;
}

function CriterionRow({ criterion }: { criterion: RubricCriterion }) {
  const score = criterion.score;
  const disagreement =
    criterion.corpus_direction === 'disagreed' || criterion.corpus_direction === 'mixed';

  return (
    <details className="criterion-row">
      <summary>
        <div className="criterion-heading">
          <span>{criterion.label}</span>
          <span className="criterion-value">
            {score === null ? 'Unavailable' : score.toFixed(0)}
          </span>
        </div>
        <div className="criterion-track" aria-hidden="true">
          <span style={{ width: `${score ?? 0}%` }} />
        </div>
        <div className="criterion-meta">
          <span className={`band band-${criterion.band ?? 'unknown'}`}>
            <BandIcon band={criterion.band} />
            {bandLabel(criterion.band)}
          </span>
          <span>{Math.round(criterion.coverage * 100)}% measured</span>
          {disagreement && <span className="corpus-disagreement">Corpus disagreement</span>}
        </div>
      </summary>
      <div className="criterion-disclosure">
        <p><strong>Formula:</strong> <code>{criterion.formula}</code></p>
        <p><strong>Evidence:</strong> {criterion.evidence_type}</p>
        <div className="table-scroll" tabIndex={0} aria-label={`${criterion.label} measured inputs`}>
          <table className="data-table compact-table">
            <thead>
              <tr>
                <th scope="col">Input</th>
                <th scope="col">Measured</th>
                <th scope="col">Rubric percentile</th>
                <th scope="col">Corpus check</th>
              </tr>
            </thead>
            <tbody>
              {criterion.measured_inputs.map((input) => (
                <tr key={input.key}>
                  <td><code>{input.key}</code></td>
                  <td className="text-data">
                    {input.raw_value === null ? input.reason ?? 'Unavailable' : input.raw_value.toFixed(3)}
                  </td>
                  <td className="text-data">
                    {input.signed_percentile === null ? 'Withheld' : input.signed_percentile.toFixed(1)}
                  </td>
                  <td>{input.corpus_agreement.replaceAll('_', ' ')}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="data-note">
          References: {criterion.sources.join(' · ')}
        </p>
      </div>
    </details>
  );
}

export function RubricBars({ rubric }: { rubric: RubricResult }) {
  return (
    <div className="rubric-panel">
      <div className="rubric-summary">
        <div>
          <span className="eyebrow">Design rubric</span>
          <strong className="rubric-score">
            {rubric.score === null ? 'Score withheld' : `${rubric.score.toFixed(0)} / 100`}
          </strong>
        </div>
        <div className="coverage-block">
          <span>Coverage</span>
          <strong className="text-data">{Math.round(rubric.score_coverage * 100)}%</strong>
        </div>
      </div>
      {!rubric.available && rubric.withheld_reason && (
        <p className="inline-notice">{rubric.withheld_reason}</p>
      )}
      <div className="criterion-list">
        {rubric.criteria.map((criterion) => (
          <CriterionRow criterion={criterion} key={criterion.key} />
        ))}
      </div>
      <p className="data-note">
        {rubric.label}. This is a visual-design assessment, not a performance prediction.
      </p>
    </div>
  );
}
