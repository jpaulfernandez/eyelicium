import React from 'react';
import { Figure } from './Figure';
import { featureLabel } from '../../lib/datasetShape';
import type { FeatureWeight } from '../../lib/releaseMetrics';

/**
 * Signed coefficients of the fitted logistic model, diverging from zero.
 *
 * Warm/cool poles with a real zero in the middle: the sign is the whole point,
 * so a one-directional bar chart would throw away the information. Magnitudes
 * are standardised coefficients, comparable to each other and to nothing else.
 */
export function FeatureWeights({ weights }: { weights: FeatureWeight[] }) {
  const maxWeight = Math.max(...weights.map((w) => Math.abs(w.weight)), 0.0001);

  return (
    <Figure
      title="Which measurements the model leaned on"
      note={
        <>
          The 15 largest weights out of 34. Bars to the right pushed a thumbnail towards
          &ldquo;out-performed its channel&rdquo;, bars to the left towards
          &ldquo;under-performed&rdquo;. These are associations inside a weak model, not advice —
          nothing here says changing one would change a view count.
        </>
      }
      table={
        <table className="data-table">
          <thead>
            <tr>
              <th scope="col">Measurement</th>
              <th scope="col">Direction</th>
              <th scope="col">Weight</th>
            </tr>
          </thead>
          <tbody>
            {weights.map((w) => (
              <tr key={w.feature}>
                <td>{featureLabel(w.feature)}</td>
                <td>{w.weight >= 0 ? 'Towards out-performed' : 'Towards under-performed'}</td>
                <td className="text-data">{w.weight.toFixed(4)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      }
    >
      <div className="diverge">
        {weights.map((w) => {
          const share = (Math.abs(w.weight) / maxWeight) * 50;
          const positive = w.weight >= 0;
          return (
            <div className="diverge-row" key={w.feature}>
              <p className="diverge-label">{featureLabel(w.feature)}</p>
              <div className="diverge-track">
                <span className="diverge-zero" aria-hidden="true" />
                <span
                  className={`diverge-fill ${positive ? 'diverge-up' : 'diverge-down'}`}
                  style={
                    positive
                      ? { left: '50%', width: `${share}%` }
                      : { right: '50%', width: `${share}%` }
                  }
                />
              </div>
              <p className="diverge-value text-data">{w.weight.toFixed(3)}</p>
            </div>
          );
        })}
        <div className="diverge-axis" aria-hidden="true">
          <span>← under-performed</span>
          <span>out-performed →</span>
        </div>
      </div>
    </Figure>
  );
}
