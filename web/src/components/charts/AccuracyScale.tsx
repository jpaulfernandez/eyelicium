import React from 'react';
import { Figure } from './Figure';

/**
 * The headline chart: where the measured accuracy actually landed.
 *
 * One shared axis carries three things a reader needs at once — the coin flip
 * we had to beat, the bar we set ourselves before measuring, and the interval
 * the real result occupies. The shuffled-label row sits on the same axis so the
 * "is any of this real" question is answered by looking down a column.
 */

const DOMAIN_MIN = 0.49;
const DOMAIN_MAX = 0.6;
const TICKS = [0.5, 0.52, 0.54, 0.56, 0.58, 0.6];

function pos(value: number): number {
  const clamped = Math.min(DOMAIN_MAX, Math.max(DOMAIN_MIN, value));
  return ((clamped - DOMAIN_MIN) / (DOMAIN_MAX - DOMAIN_MIN)) * 100;
}

const pct = (value: number) => `${(value * 100).toFixed(1)}%`;

export function AccuracyScale({
  observed,
  ci,
  gate,
  permutation,
}: {
  observed: number;
  ci: [number, number];
  gate: number;
  permutation: { mean: number; p99: number } | null;
}) {
  const [ciLow, ciHigh] = ci;

  return (
    <Figure
      title="Where the accuracy landed"
      note={
        <>
          Accuracy on a typical channel, measured on channels held out of fitting. The bar to
          ship was fixed at {pct(gate)} before anything was measured, and the result sits below
          it. The top of the interval does stretch past the bar — which is why the gate is
          written on the measured value rather than on the most flattering end of its range.
        </>
      }
      table={
        <table className="data-table">
          <thead>
            <tr>
              <th scope="col">Marker</th>
              <th scope="col">Value</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>Coin flip</td>
              <td className="text-data">50.0%</td>
            </tr>
            <tr>
              <td>Measured on real labels</td>
              <td className="text-data">{pct(observed)}</td>
            </tr>
            <tr>
              <td>95% confidence interval</td>
              <td className="text-data">
                {pct(ciLow)} – {pct(ciHigh)}
              </td>
            </tr>
            <tr>
              <td>Bar required to ship (G6)</td>
              <td className="text-data">{pct(gate)}</td>
            </tr>
            {permutation && (
              <>
                <tr>
                  <td>Shuffled labels — middle of 100 refits</td>
                  <td className="text-data">{pct(permutation.mean)}</td>
                </tr>
                <tr>
                  <td>Shuffled labels — 99th percentile</td>
                  <td className="text-data">{pct(permutation.p99)}</td>
                </tr>
              </>
            )}
          </tbody>
        </table>
      }
    >
      <div className="scale">
        <div className="scale-rows">
          {/* The gate and the coin flip are the two reference lines; they span
              every row so a value can be read against them by eye. */}
          <span className="scale-rule scale-rule-chance" style={{ left: `${pos(0.5)}%` }} aria-hidden="true" />
          <span className="scale-rule scale-rule-gate" style={{ left: `${pos(gate)}%` }} aria-hidden="true" />

          <div className="scale-row">
            <p className="scale-row-label">
              Real labels
              <span className="text-mute"> · held out</span>
            </p>
            <div className="scale-track">
              <span
                className="scale-ci"
                style={{ left: `${pos(ciLow)}%`, width: `${pos(ciHigh) - pos(ciLow)}%` }}
              >
                <span className="visually-hidden">
                  95% confidence interval {pct(ciLow)} to {pct(ciHigh)}
                </span>
              </span>
              <span className="scale-point" style={{ left: `${pos(observed)}%` }}>
                <span className="visually-hidden">measured {pct(observed)}</span>
              </span>
              <span className="scale-value" style={{ left: `${pos(observed)}%` }}>
                {pct(observed)}
              </span>
            </div>
          </div>

          {permutation && (
            <div className="scale-row">
              <p className="scale-row-label">
                Shuffled labels
                <span className="text-mute"> · 100 refits</span>
              </p>
              <div className="scale-track">
                <span
                  className="scale-null"
                  style={{
                    left: `${pos(permutation.mean)}%`,
                    width: `${Math.max(pos(permutation.p99) - pos(permutation.mean), 0.6)}%`,
                  }}
                >
                  <span className="visually-hidden">
                    middle {pct(permutation.mean)} to 99th percentile {pct(permutation.p99)}
                  </span>
                </span>
                <span className="scale-value scale-value-mute" style={{ left: `${pos(permutation.p99)}%` }}>
                  {pct(permutation.p99)}
                </span>
              </div>
            </div>
          )}
        </div>

        <div className="scale-axis" aria-hidden="true">
          {TICKS.map((tick) => (
            <span key={tick} className="scale-tick" style={{ left: `${pos(tick)}%` }}>
              {(tick * 100).toFixed(0)}%
            </span>
          ))}
        </div>

        <div className="scale-legend" aria-hidden="true">
          <span className="legend-item">
            <span className="legend-swatch legend-swatch-point" />
            Measured, with 95% interval
          </span>
          <span className="legend-item">
            <span className="legend-swatch legend-swatch-null" />
            Range under shuffled labels
          </span>
          <span className="legend-item">
            <span className="legend-swatch legend-swatch-gate" />
            {pct(gate)} bar to ship
          </span>
          <span className="legend-item">
            <span className="legend-swatch legend-swatch-chance" />
            50% coin flip
          </span>
        </div>
      </div>
    </Figure>
  );
}
