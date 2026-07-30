import React from 'react';
import { Figure } from './Figure';

/**
 * Where the (little) signal comes from: image features, title features, both,
 * and the estimator we rejected.
 *
 * Dots on a common axis rather than bars, because the interesting range is
 * 0.50–0.56 and bars drawn on a truncated baseline would exaggerate differences
 * of half a percent into something that looks decisive.
 */

const DOMAIN_MIN = 0.5;
const DOMAIN_MAX = 0.56;
const TICKS = [0.5, 0.52, 0.54, 0.56];

export interface AucRow {
  label: string;
  detail: string;
  value: number;
  selected?: boolean;
}

function pos(value: number): number {
  const clamped = Math.min(DOMAIN_MAX, Math.max(DOMAIN_MIN, value));
  return ((clamped - DOMAIN_MIN) / (DOMAIN_MAX - DOMAIN_MIN)) * 100;
}

export function AucDots({ rows }: { rows: AucRow[] }) {
  return (
    <Figure
      title="What the signal is made of"
      note={
        <>
          Pooled accuracy for each cut of the features, all measured on held-out channels. The
          image and the title carry about the same tiny amount, and adding them together barely
          adds up — which is the shape you see when features are weak rather than complementary.
        </>
      }
      table={
        <table className="data-table">
          <thead>
            <tr>
              <th scope="col">Feature set</th>
              <th scope="col">Pooled AUC</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.label}>
                <td>
                  {row.label}
                  <br />
                  <span className="text-14 text-mute">{row.detail}</span>
                </td>
                <td className="text-data">{(row.value * 100).toFixed(2)}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      }
    >
      <div className="dots">
        {rows.map((row) => (
          <div className="dots-row" key={row.label}>
            <p className="dots-label">
              {row.label}
              <span className="text-mute"> · {row.detail}</span>
            </p>
            <div className="dots-track">
              <span className="dots-stem" style={{ width: `${pos(row.value)}%` }} aria-hidden="true" />
              <span
                className={`dots-dot${row.selected ? ' dots-dot-selected' : ''}`}
                style={{ left: `${pos(row.value)}%` }}
              />
              <span className="dots-value" style={{ left: `${pos(row.value)}%` }}>
                {(row.value * 100).toFixed(1)}%
              </span>
            </div>
          </div>
        ))}
        <div className="dots-axis" aria-hidden="true">
          {TICKS.map((tick) => (
            <span key={tick} className="scale-tick" style={{ left: `${pos(tick)}%` }}>
              {(tick * 100).toFixed(0)}%
            </span>
          ))}
        </div>
        <p className="figure-foot">
          Left edge is 50% — a coin flip. The axis stops at 56% because nothing here got near it.
        </p>
      </div>
    </Figure>
  );
}
