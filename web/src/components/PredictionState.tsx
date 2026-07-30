import React from 'react';
import { LockKeyhole } from 'lucide-react';
import { GatedPrediction } from '../lib/api';

export function PredictionState({ prediction }: { prediction: GatedPrediction }) {
  if (prediction.available) {
    return (
      <div className="prediction-panel" role="status">
        <div className="prediction-summary">
          <strong>Empirical prediction available</strong>
          <span className="data-note">
            {prediction.prediction_horizon_days !== undefined && (
              <>{prediction.prediction_horizon_days.toFixed(0)}-day horizon</>
            )}
            {prediction.feature_coverage !== undefined && (
              <> · {(prediction.feature_coverage * 100).toFixed(0)}% feature coverage</>
            )}
          </span>
        </div>
        {prediction.relative_lift !== undefined && (
          <div className="prediction-metric">
            <strong className="text-data">
              {prediction.relative_lift >= 0 ? '+' : ''}
              {(prediction.relative_lift * 100).toFixed(1)}%
            </strong>
            <span>expected relative lift</span>
          </div>
        )}
        {prediction.probabilities && (
          <div className="probability-list">
            {Object.entries(prediction.probabilities).map(([label, probability]) => (
              <div key={label}>
                <span>{label}</span>
                <strong className="text-data">{(probability * 100).toFixed(1)}%</strong>
              </div>
            ))}
          </div>
        )}
        {prediction.ordering && (
          <ol className="prediction-ordering">
            {prediction.ordering.map((row) => (
              <li key={row.candidate}>
                <span>#{row.rank}</span>
                <strong>Candidate {row.candidate}</strong>
                <span className="text-data">{row.predicted_residual.toFixed(3)}</span>
              </li>
            ))}
          </ol>
        )}
      </div>
    );
  }

  return (
    <div className="withheld-panel" role="status">
      <LockKeyhole aria-hidden="true" size={20} />
      <div>
        <strong>Empirical prediction is withheld</strong>
        <p>{prediction.reason}</p>
        <p className="data-note">
          Output: {prediction.output.replaceAll('_', ' ')}
        </p>
      </div>
    </div>
  );
}
