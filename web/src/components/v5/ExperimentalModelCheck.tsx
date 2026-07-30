import {
  BarChart3,
  CircleDashed,
  FlaskConical,
  Tags,
} from 'lucide-react';
import type {
  V5ExperimentalModel,
  V5ExperimentalRegression,
} from '../../lib/api';

function regressionDirection(
  direction: V5ExperimentalRegression['direction'],
): string {
  if (direction === 'above_baseline_signal') {
    return 'Above the model’s centered baseline';
  }
  if (direction === 'below_baseline_signal') {
    return 'Below the model’s centered baseline';
  }
  return 'Near the model’s centered baseline';
}

function UnavailableModel({ model }: { model: V5ExperimentalModel }) {
  return (
    <section
      className="v5-experimental-section is-unavailable"
      aria-labelledby="experimental-model-title"
    >
      <div className="v5-model-layer-header">
        <div className="v5-layer-label">
          <FlaskConical aria-hidden="true" size={13} />
          Experimental model check
        </div>
        <span className="band band-unavailable">Unavailable</span>
      </div>
      <div className="v5-model-unavailable">
        <CircleDashed aria-hidden="true" size={24} />
        <div>
          <h2 id="experimental-model-title">The research model did not run</h2>
          <p>{model.reason ?? 'The required model evidence was unavailable.'}</p>
          <small>The fixed framework review above is complete and unaffected.</small>
        </div>
      </div>
    </section>
  );
}

export function ExperimentalModelCheck({
  model,
}: {
  model: V5ExperimentalModel | null;
}) {
  if (!model) return null;
  if (!model.available || !model.classification || !model.regression) {
    return <UnavailableModel model={model} />;
  }

  const topSuggestion = model.classification.suggestions[0];

  return (
    <section
      className="v5-experimental-section"
      aria-labelledby="experimental-model-title"
    >
      <div className="v5-model-layer-header">
        <div className="v5-layer-label">
          <FlaskConical aria-hidden="true" size={13} />
          Experimental model check
        </div>
      </div>

      <div className="v5-section-heading">
        <div>
          <span className="eyebrow">Separate from the fixed rubric</span>
          <h2 id="experimental-model-title">A second reading from the trained model</h2>
        </div>
        <p>
          Classification and regression share one learned representation. Neither
          output changes the framework score, category reference, or recommendations.
        </p>
      </div>

      <div className="v5-experimental-layout">
        <div className="v5-model-classification">
          <div className="v5-model-check-heading">
            <Tags aria-hidden="true" size={18} />
            <div>
              <span className="eyebrow">Classification</span>
              <h3>Suggested official YouTube category</h3>
            </div>
          </div>

          {topSuggestion ? (
            <>
              <p className="v5-model-primary-reading">
                <strong>{topSuggestion.label}</strong>
                <span className="text-data">
                  {(topSuggestion.probability * 100).toFixed(1)}% model probability
                </span>
              </p>
              <ol className="v5-category-suggestions">
                {model.classification.suggestions.map((suggestion) => (
                  <li key={suggestion.category_id}>
                    <span>{suggestion.label}</span>
                    <span className="v5-suggestion-track" aria-hidden="true">
                      <i style={{ width: `${suggestion.probability * 100}%` }} />
                    </span>
                    <span className="text-data">
                      {(suggestion.probability * 100).toFixed(1)}%
                    </span>
                  </li>
                ))}
              </ol>
            </>
          ) : (
            <p>No category suggestion was returned.</p>
          )}

          <p className="v5-model-caveat">{model.classification.caveat}</p>
        </div>

        <div className="v5-model-regression">
          <div className="v5-model-check-heading">
            <BarChart3 aria-hidden="true" size={18} />
            <div>
              <span className="eyebrow">Regression</span>
              <h3>No reliable performance conclusion</h3>
            </div>
          </div>
          <span className="band band-unavailable">Not decision-grade</span>
          <p>{model.regression.caveat}</p>

          <details className="v5-regression-disclosure">
            <summary>Show the continuous research output</summary>
            <dl>
              <div>
                <dt>Model reading</dt>
                <dd>{regressionDirection(model.regression.direction)}</dd>
              </div>
              <div>
                <dt>Log-relative output</dt>
                <dd className="text-data">
                  {model.regression.estimate_log_ratio >= 0 ? '+' : ''}
                  {model.regression.estimate_log_ratio.toFixed(3)}
                </dd>
              </div>
              <div>
                <dt>Held-out R²</dt>
                <dd className="text-data">
                  {model.regression.validation.r2.toFixed(3)}
                </dd>
              </div>
              <div>
                <dt>Pairwise accuracy</dt>
                <dd className="text-data">
                  {(model.regression.validation.pairwise_accuracy * 100).toFixed(1)}%
                </dd>
              </div>
            </dl>
            <p>
              The continuous output estimates a channel-normalized log outcome used
              in the experiment. It is shown for traceability, not as a forecast.
            </p>
          </details>
        </div>
      </div>

      <details className="v5-model-evidence">
        <summary>Model validation and artifact evidence</summary>
        <div>
          <dl>
            <div>
              <dt>Classification macro-F1</dt>
              <dd className="text-data">
                {model.classification.macro_f1.toFixed(3)}
              </dd>
            </div>
            <div>
              <dt>Balanced accuracy</dt>
              <dd className="text-data">
                {model.classification.balanced_accuracy.toFixed(3)}
              </dd>
            </div>
            <div>
              <dt>Feature coverage</dt>
              <dd className="text-data">
                {Math.round((model.feature_coverage ?? 0) * 100)}%
              </dd>
            </div>
            <div>
              <dt>Rubric affected</dt>
              <dd>No</dd>
            </div>
          </dl>
          <div className="v5-model-artifacts">
            {Object.entries(model.artifacts).map(([label, artifact]) => (
              <p key={label}>
                <span>{label}</span>
                <code>{artifact.path}</code>
                <small className="text-data" title={artifact.sha256}>
                  {artifact.sha256}
                </small>
              </p>
            ))}
          </div>
        </div>
      </details>
    </section>
  );
}
