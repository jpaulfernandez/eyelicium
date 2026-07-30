import React from 'react';
import { Figure } from './Figure';

/**
 * Horizontal count bars on a real zero baseline — used for the distributions
 * that describe the training set (videos per channel, video age, category mix).
 *
 * One series, one colour: the bar length already encodes the count, so shading
 * by size would spend the colour channel on information the chart shows twice.
 */
export interface BarRow {
  label: string;
  value: number;
}

export function BarList({
  title,
  note,
  rows,
  unit,
  columnLabel,
  footnote,
  showShare = true,
  compact = false,
}: {
  title: string;
  note?: React.ReactNode;
  rows: BarRow[];
  /** Plural noun for what a value counts, e.g. "videos". */
  unit: string;
  /** Header for the label column in the table twin. */
  columnLabel: string;
  footnote?: React.ReactNode;
  showShare?: boolean;
  /** Keep labels above their bars — for charts sitting in a half-width column,
   *  where a label gutter would squeeze the track down to nothing. */
  compact?: boolean;
}) {
  const max = Math.max(...rows.map((r) => r.value), 1);
  const total = rows.reduce((sum, r) => sum + r.value, 0);

  return (
    <Figure
      title={title}
      note={note}
      table={
        <table className="data-table">
          <thead>
            <tr>
              <th scope="col">{columnLabel}</th>
              <th scope="col">{unit[0].toUpperCase() + unit.slice(1)}</th>
              {showShare && <th scope="col">Share</th>}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.label}>
                <td>{row.label}</td>
                <td className="text-data">{row.value.toLocaleString()}</td>
                {showShare && (
                  <td className="text-data">{((row.value / total) * 100).toFixed(1)}%</td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      }
    >
      <div className={`barlist${compact ? ' barlist-compact' : ''}`}>
        {rows.map((row) => (
          <div className="barlist-row" key={row.label}>
            <p className="barlist-label">{row.label}</p>
            <div className="barlist-track">
              <span
                className="barlist-fill"
                style={{ width: `${Math.max((row.value / max) * 100, row.value > 0 ? 1.5 : 0)}%` }}
              />
            </div>
            <p className="barlist-value text-data">{row.value.toLocaleString()}</p>
          </div>
        ))}
      </div>
      {footnote && <p className="figure-foot">{footnote}</p>}
    </Figure>
  );
}
