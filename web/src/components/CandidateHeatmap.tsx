import React from 'react';
import { CriterionDifferenceRow } from '../lib/api';

function cellTone(value: number | null, scores: Array<number | null>): string {
  if (value === null) return 'heat-unavailable';
  const available = scores.filter((score): score is number => score !== null);
  if (available.length < 2) return 'heat-mid';
  const min = Math.min(...available);
  const max = Math.max(...available);
  if (max === min) return 'heat-mid';
  const normalized = (value - min) / (max - min);
  if (normalized > 0.66) return 'heat-high';
  if (normalized < 0.34) return 'heat-low';
  return 'heat-mid';
}

export function CandidateHeatmap({
  rows,
  count,
}: {
  rows: CriterionDifferenceRow[];
  count: number;
}) {
  return (
    <div className="table-scroll" tabIndex={0} aria-label="Criterion difference heatmap">
      <table className="data-table heatmap-table">
        <thead>
          <tr>
            <th scope="col">Criterion</th>
            {Array.from({ length: count }, (_, index) => (
              <th scope="col" key={index}>Candidate {index + 1}</th>
            ))}
            <th scope="col">Spread</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.criterion}>
              <th scope="row">{row.label}</th>
              {row.scores.map((score, index) => (
                <td className={cellTone(score, row.scores)} key={index}>
                  {score === null ? 'Unavailable' : score.toFixed(0)}
                </td>
              ))}
              <td className="text-data">
                {row.spread === null ? '—' : row.spread.toFixed(1)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
