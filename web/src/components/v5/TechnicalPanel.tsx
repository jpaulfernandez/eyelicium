'use client';

import React from 'react';
import { FlaskConical } from 'lucide-react';

/**
 * Everything the default view hides.
 *
 * Nothing here is new computation: it is the same run reported with its method,
 * its uncertainty and its provenance attached. Off by default, because a
 * creator does not need macro F1 to decide whether their text is too small.
 */

interface Interval {
  low: number;
  high: number;
  channels?: number;
}

function formatInterval(interval: Interval | null | undefined) {
  if (!interval) return null;
  return `[${interval.low.toFixed(3)}, ${interval.high.toFixed(3)}]`;
}

function Row({
  term,
  value,
  interval,
  note,
}: {
  term: string;
  value: React.ReactNode;
  interval?: Interval | null;
  note?: string;
}) {
  const range = formatInterval(interval);
  return (
    <div>
      <dt>{term}</dt>
      <dd>
        <span className="text-data">{value}</span>
        {range && <small className="text-data"> 95% CI {range}</small>}
        {note && <small>{note}</small>}
      </dd>
    </div>
  );
}

type Technical = Record<string, any>;

export function TechnicalPanel({ technical }: { technical: Technical | null }) {
  if (!technical || technical.available === false) return null;

  const classification = technical.classification ?? {};
  const gap = technical.convention_gap ?? {};
  const regression = technical.performance_regression ?? {};
  const rubric = technical.rubric ?? {};

  return (
    <details className="v5-technical">
      <summary>
        <FlaskConical aria-hidden="true" size={18} />
        Show the measurements
      </summary>

      <div className="v5-technical-body">
        <p className="v5-technical-intro">
          Three supervised results under one protocol: five-fold cross
          validation grouped by channel, so no channel appears in both training
          and evaluation. {technical.interval_method}
        </p>

        <section>
          <h3>Classification &mdash; official YouTube category</h3>
          <dl>
            <Row
              term="Held-out macro F1"
              value={classification.held_out_macro_f1?.toFixed(4) ?? '—'}
              interval={classification.macro_f1_interval_95}
            />
            <Row
              term="Balanced accuracy"
              value={classification.held_out_balanced_accuracy?.toFixed(4) ?? '—'}
              note="13 classes; chance is 0.077"
            />
            <Row
              term="Calibration"
              value={`T = ${classification.calibration_temperature?.toFixed(3) ?? '—'}`}
              note={`expected calibration error ${
                classification.expected_calibration_error?.toFixed(4) ?? '—'
              } after scaling`}
            />
            <Row
              term="Category fit mass"
              value={classification.category_fit_mass?.toFixed(4) ?? '—'}
              note="probability mass on this category's measured official-category mixture"
            />
          </dl>
          {Array.isArray(classification.class_probabilities) && (
            <ol className="v5-technical-probabilities">
              {classification.class_probabilities.map(
                (row: { category_id: string; label: string; probability: number }) => (
                  <li key={row.category_id}>
                    <span>{row.label}</span>
                    <span className="text-data">
                      {(row.probability * 100).toFixed(1)}%
                    </span>
                  </li>
                ),
              )}
            </ol>
          )}
        </section>

        <section>
          <h3>Regression &mdash; title to measured visual structure</h3>
          <dl>
            <Row
              term="Best held-out R²"
              value={gap.best_held_out_r2?.toFixed(4) ?? '—'}
              interval={gap.best_target_interval_95}
            />
            <Row
              term="Median held-out R² across targets"
              value={gap.median_held_out_r2?.toFixed(4) ?? '—'}
            />
            <Row
              term="Image embedding used as input"
              value={gap.image_embedding_used === false ? 'No' : 'Yes'}
              note="excluded by design; predicting an image from itself would be circular"
            />
          </dl>
        </section>

        <section>
          <h3>Regression &mdash; view residual (negative result)</h3>
          <dl>
            <Row
              term="Held-out R²"
              value={regression.held_out_r2?.toFixed(4) ?? '—'}
              interval={regression.interval_95}
            />
            <Row
              term="Spearman"
              value={regression.spearman?.toFixed(4) ?? '—'}
            />
            <Row
              term="Pairwise accuracy"
              value={
                regression.pairwise_accuracy
                  ? `${(regression.pairwise_accuracy * 100).toFixed(1)}%`
                  : '—'
              }
              note="50% is chance"
            />
          </dl>
          <p className="v5-technical-finding">{regression.finding}</p>
        </section>

        <section>
          <h3>The seven-criterion score</h3>
          <p>{rubric.note}</p>
          <dl>
            <Row
              term="Measurement coverage"
              value={
                rubric.score_coverage !== undefined
                  ? `${Math.round(rubric.score_coverage * 100)}%`
                  : '—'
              }
            />
          </dl>
        </section>

        {technical.artifacts && (
          <section>
            <h3>Artifacts</h3>
            <div className="v5-technical-artifacts">
              {Object.entries(
                technical.artifacts as Record<string, { path: string; sha256: string }>,
              ).map(([name, artifact]) => (
                <p key={name}>
                  <span>{name.replaceAll('_', ' ')}</span>
                  <code>{artifact.path}</code>
                  <small className="text-data">{artifact.sha256}</small>
                </p>
              ))}
            </div>
          </section>
        )}
      </div>
    </details>
  );
}
