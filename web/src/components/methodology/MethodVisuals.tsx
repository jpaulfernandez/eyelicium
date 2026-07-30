import React from 'react';
import {
  V4ControlResult,
  V4EvaluationRegime,
  V4MethodArtifacts,
  V4ModelAblation,
} from '../../lib/v4Artifacts';
import { Figure } from '../charts/Figure';

const ABLATION_LABELS: Record<string, string> = {
  channel_history_and_age: 'History and age',
  channel_duration_category_title_topic: 'Declared context baseline',
  baseline_plus_rubric: 'Baseline plus rubric',
  baseline_plus_frozen_embeddings_and_interactions: 'Baseline plus frozen embeddings',
  full_multimodal: 'Full multimodal',
  adaptive_history_plus_relative_thumbnail: 'Adaptive relative-thumbnail model',
};

const FEATURE_FAMILY_LABELS: Record<string, { label: string; detail: string }> = {
  history: {
    label: 'History baseline',
    detail: 'Age, expected views, and prior-history coverage',
  },
  duration: {
    label: 'Duration',
    detail: 'Log video duration',
  },
  prior_performance: {
    label: 'Earlier outcomes',
    detail: 'Level, spread, recency, trend, and class shares',
  },
  relative_measurements: {
    label: 'Thumbnail deltas',
    detail: 'Current visual measurements minus the channel history',
  },
  relative_summary: {
    label: 'Difference summary',
    detail: 'Magnitude, outlier share, and reference coverage',
  },
};

function regimeLabel(id: string): string {
  return id === 'entire_channels_held_out'
    ? 'Unseen channels'
    : id === 'rolling_chronological'
      ? 'Future uploads'
      : id.replaceAll('_', ' ');
}

function controlLabel(id: string): string {
  return id === 'image_shuffle'
    ? 'Shuffled thumbnail'
    : id === 'title_image_mismatch'
      ? 'Wrong image for title'
      : id.replaceAll('_', ' ');
}

function pct(value: number, digits = 1): string {
  return `${(value * 100).toFixed(digits)}%`;
}

function position(value: number, min: number, max: number): number {
  if (max <= min) return 0;
  return Math.min(100, Math.max(0, ((value - min) / (max - min)) * 100));
}

function ticks(min: number, max: number, count = 5): number[] {
  return Array.from({ length: count }, (_, index) => min + ((max - min) * index) / (count - 1));
}

export function TargetConstruction({
  target,
}: {
  target: V4MethodArtifacts['target'];
}) {
  return (
    <figure className="method-diagram target-construction">
      <figcaption>
        <strong>One upload is graded only against information available before it</strong>
        <span>Future uploads never enter the target or the candidate&apos;s live context.</span>
      </figcaption>
      <div
        className="target-timeline"
        role="img"
        aria-label={`Between ${target.minimumPriorUploads} and ${target.maximumPriorUploads} earlier eligible uploads establish an age-adjusted baseline. The current upload is compared with that baseline. Future uploads are excluded.`}
      >
        <div className="timeline-history">
          <span className="timeline-dots" aria-hidden="true">
            {Array.from({ length: 8 }, (_, index) => <i key={index} />)}
          </span>
          <strong>{target.minimumPriorUploads}–{target.maximumPriorUploads} earlier uploads</strong>
          <small>Channel history only</small>
        </div>
        <span className="timeline-connector" aria-hidden="true" />
        <div className="timeline-baseline">
          <span>Age-adjusted expectation</span>
          <strong>baseline views</strong>
        </div>
        <span className="timeline-connector" aria-hidden="true" />
        <div className="timeline-current">
          <span>Current upload</span>
          <strong>observed ÷ expected</strong>
        </div>
        <span className="timeline-future" aria-label="Future uploads excluded">
          future excluded
        </span>
      </div>
      <div className="target-equation">
        <code>y = {target.formula}</code>
        <span>
          Shown publicly as <code>{target.publicMetric}</code>
        </span>
      </div>
      <div className="target-bands" aria-label="Performance class thresholds">
        <span>
          <strong>&lt; {target.underperformBelowRatio.toFixed(2)}×</strong>
          underperform
        </span>
        <span>
          <strong>{target.underperformBelowRatio.toFixed(2)}–{target.outperformAboveRatio.toFixed(2)}×</strong>
          neutral
        </span>
        <span>
          <strong>&gt; {target.outperformAboveRatio.toFixed(2)}×</strong>
          outperform
        </span>
      </div>
    </figure>
  );
}

export function ModelBlend({ model }: { model: V4MethodArtifacts['model'] }) {
  return (
    <figure className="method-diagram model-blend">
      <figcaption>
        <strong>A fixed blend balances stability with thumbnail sensitivity</strong>
        <span>Both learners predict the same relative-performance residual.</span>
      </figcaption>
      <div className="blend-input">
        <span>Shared input</span>
        <strong>{model.featureCount} adaptive features from strictly earlier context</strong>
      </div>
      <div className="blend-paths">
        <section aria-label="Ridge history component">
          <div className="blend-weight">{pct(model.history.weight, 0)}</div>
          <span className="eyebrow">Stable anchor</span>
          <h3>Standardized Ridge</h3>
          <p>Three history features, with strong regularization at α = {model.history.alpha.toFixed(0)}.</p>
        </section>
        <section aria-label="LightGBM adaptive component">
          <div className="blend-weight">{pct(model.adaptive.weight, 0)}</div>
          <span className="eyebrow">Adaptive signal</span>
          <h3>LightGBM with Huber loss</h3>
          <p>
            {model.adaptive.estimators} shallow trees, depth {model.adaptive.maxDepth}, with
            robust loss for a heavy-tailed target.
          </p>
        </section>
      </div>
      <div className="feature-composition" aria-label="Adaptive feature composition">
        <div className="feature-stack" aria-hidden="true">
          {model.featureFamilies.map((family) => (
            <span
              className={`feature-family feature-family-${family.id}`}
              key={family.id}
              style={{ width: `${(family.count / model.featureCount) * 100}%` }}
            />
          ))}
        </div>
        <dl>
          {model.featureFamilies.map((family) => {
            const copy = FEATURE_FAMILY_LABELS[family.id] ?? {
              label: family.id.replaceAll('_', ' '),
              detail: '',
            };
            return (
              <div key={family.id}>
                <dt>
                  <span className={`feature-key feature-key-${family.id}`} aria-hidden="true" />
                  {copy.label}
                </dt>
                <dd>
                  <strong className="text-data">{family.count}</strong>
                  <span>{copy.detail}</span>
                </dd>
              </div>
            );
          })}
        </dl>
      </div>
      <div className="blend-output">
        <span>Weighted mean</span>
        <strong>ŷ → relative lift, class probability, candidate order</strong>
      </div>
    </figure>
  );
}

export function AblationMaeChart({ models }: { models: V4ModelAblation[] }) {
  const intervalValues = models.flatMap((model) => {
    const spread = model.primaryStandardError ?? 0;
    return [model.primaryMeanMae - spread, model.primaryMeanMae + spread];
  });
  const min = Math.floor((Math.min(...intervalValues) - 0.005) * 100) / 100;
  const max = Math.ceil((Math.max(...intervalValues) + 0.005) * 100) / 100;
  const axisTicks = ticks(min, max);
  const selected = models.find((model) => model.selected);
  const ablationDescription = selected
    ? `A dot plot comparing mean absolute error for ${models.length} candidate models. ${
        ABLATION_LABELS[selected.id] ?? selected.id.replaceAll('_', ' ')
      } has the lowest displayed error at ${selected.primaryMeanMae.toFixed(3)} and was selected.`
    : `A dot plot comparing mean absolute error for ${models.length} candidate models.`;

  return (
    <Figure
      title="Model selection: more features were not automatically better"
      note="Mean absolute error across five entire-channel holdout folds. Lower is better. Whiskers show one standard error; the violet row is the released model."
      table={
        <table className="data-table">
          <thead>
            <tr>
              <th scope="col">Candidate</th>
              <th scope="col">Features</th>
              <th scope="col">Unseen-channel MAE</th>
              <th scope="col">Future-upload MAE</th>
              <th scope="col">Decision</th>
            </tr>
          </thead>
          <tbody>
            {models.map((model) => (
              <tr key={model.id}>
                <td>{ABLATION_LABELS[model.id] ?? model.id.replaceAll('_', ' ')}</td>
                <td className="text-data">{model.features.toLocaleString()}</td>
                <td className="text-data">{model.primaryMeanMae.toFixed(3)}</td>
                <td className="text-data">{model.secondaryMeanMae.toFixed(3)}</td>
                <td>{model.selected ? 'Selected' : 'Not selected'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      }
    >
      <div
        className="ablation-chart"
        role="img"
        aria-label={ablationDescription}
      >
        <div className="ablation-rows">
          {models.map((model) => {
            const spread = model.primaryStandardError ?? 0;
            const low = model.primaryMeanMae - spread;
            const high = model.primaryMeanMae + spread;
            return (
              <div
                className={`ablation-row${model.selected ? ' ablation-row-selected' : ''}`}
                key={model.id}
              >
                <span className="ablation-label">
                  <strong>{ABLATION_LABELS[model.id] ?? model.id.replaceAll('_', ' ')}</strong>
                  <small>{model.features.toLocaleString()} features</small>
                </span>
                <span className="ablation-track" aria-hidden="true">
                  <i
                    className="ablation-whisker"
                    style={{
                      left: `${position(low, min, max)}%`,
                      width: `${position(high, min, max) - position(low, min, max)}%`,
                    }}
                  />
                  <i
                    className="ablation-point"
                    style={{ left: `${position(model.primaryMeanMae, min, max)}%` }}
                  />
                </span>
                <strong className="text-data">{model.primaryMeanMae.toFixed(3)}</strong>
              </div>
            );
          })}
        </div>
        <div className="method-axis" aria-hidden="true">
          <span />
          <div>
            {axisTicks.map((tick) => (
              <i key={tick} style={{ left: `${position(tick, min, max)}%` }}>
                {tick.toFixed(2)}
              </i>
            ))}
          </div>
          <span>MAE</span>
        </div>
      </div>
    </Figure>
  );
}

export function EvaluationCharts({
  regimes,
  minimumMaeImprovement,
  minimumPairwiseAccuracy,
}: {
  regimes: V4EvaluationRegime[];
  minimumMaeImprovement: number;
  minimumPairwiseAccuracy: number;
}) {
  const evaluated = regimes.filter(
    (regime) => regime.regression && regime.ranking && regime.calibration,
  );
  const improvementMax = Math.max(
    minimumMaeImprovement * 1.35,
    ...evaluated.map((regime) => regime.regression?.ci95[1] ?? 0),
  );
  const rankingMin = 0.5;
  const rankingMax = Math.max(
    0.62,
    ...evaluated.map((regime) => regime.ranking?.candidatePairwiseAccuracy ?? 0),
  );
  const brierValues = evaluated.flatMap((regime) => [
    regime.calibration?.baselineBrier ?? 0,
    regime.calibration?.candidateBrier ?? 0,
  ]);
  const brierMin = Math.floor((Math.min(...brierValues) - 0.01) * 100) / 100;
  const brierMax = Math.ceil((Math.max(...brierValues) + 0.01) * 100) / 100;
  const improvementDescription = evaluated
    .map(
      (regime) =>
        `${regimeLabel(regime.id)} ${pct(regime.regression!.relativeImprovement, 2)}`,
    )
    .join('; ');
  const rankingDescription = evaluated
    .map(
      (regime) =>
        `${regimeLabel(regime.id)} ${pct(regime.ranking!.candidatePairwiseAccuracy, 2)}, baseline ${pct(regime.ranking!.baselinePairwiseAccuracy, 2)}`,
    )
    .join('; ');
  const calibrationDescription = evaluated
    .map(
      (regime) =>
        `${regimeLabel(regime.id)} baseline Brier ${regime.calibration!.baselineBrier.toFixed(3)}, V4.1 Brier ${regime.calibration!.candidateBrier.toFixed(3)}, expected calibration error ${regime.calibration!.candidateEce.toFixed(3)}`,
    )
    .join('; ');

  return (
    <div className="evaluation-figures">
      <Figure
        title="Error reduction cleared the 5% release bar"
        note="Relative MAE improvement over the declared context baseline. Higher is better; intervals are paired 95% bootstrap intervals."
        table={
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col">Regime</th>
                <th scope="col">Baseline MAE</th>
                <th scope="col">V4.1 MAE</th>
                <th scope="col">Improvement</th>
                <th scope="col">95% interval</th>
              </tr>
            </thead>
            <tbody>
              {evaluated.map((regime) => (
                <tr key={regime.id}>
                  <td>{regimeLabel(regime.id)}</td>
                  <td className="text-data">{regime.regression?.baselineMae.toFixed(3)}</td>
                  <td className="text-data">{regime.regression?.candidateMae.toFixed(3)}</td>
                  <td className="text-data">{pct(regime.regression?.relativeImprovement ?? 0, 2)}</td>
                  <td className="text-data">
                    {pct(regime.regression?.ci95[0] ?? 0, 2)} to{' '}
                    {pct(regime.regression?.ci95[1] ?? 0, 2)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        }
      >
        <div
          className="metric-chart"
          role="img"
          aria-label={`V4.1 relative mean absolute error improvement: ${improvementDescription}. The release bar is ${pct(minimumMaeImprovement, 0)}.`}
        >
          {evaluated.map((regime) => {
            const metric = regime.regression!;
            return (
              <div className="metric-row" key={regime.id}>
                <span className="metric-label">{regimeLabel(regime.id)}</span>
                <span className="metric-track" aria-hidden="true">
                  <i
                    className="metric-fill"
                    style={{
                      width: `${position(metric.relativeImprovement, 0, improvementMax)}%`,
                    }}
                  />
                  <i
                    className="metric-interval"
                    style={{
                      left: `${position(metric.ci95[0], 0, improvementMax)}%`,
                      width: `${position(metric.ci95[1], 0, improvementMax) - position(metric.ci95[0], 0, improvementMax)}%`,
                    }}
                  />
                  <i
                    className="metric-point"
                    style={{ left: `${position(metric.relativeImprovement, 0, improvementMax)}%` }}
                  />
                  <i
                    className="metric-gate"
                    style={{ left: `${position(minimumMaeImprovement, 0, improvementMax)}%` }}
                  />
                </span>
                <strong className="text-data">{pct(metric.relativeImprovement, 2)}</strong>
              </div>
            );
          })}
          <div className="metric-legend">
            <span><i className="legend-gate" />{pct(minimumMaeImprovement, 0)} release bar</span>
            <span><i className="legend-interval" />95% interval</span>
          </div>
        </div>
      </Figure>

      <Figure
        title="Pairwise ranking is useful, not certain"
        note="For two uploads from the same channel, this measures how often the stronger observed result is ordered first. The connector runs from the baseline square to the V4.1 circle."
        table={
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col">Regime</th>
                <th scope="col">Baseline accuracy</th>
                <th scope="col">V4.1 accuracy</th>
                <th scope="col">Improvement</th>
                <th scope="col">Pairs</th>
              </tr>
            </thead>
            <tbody>
              {evaluated.map((regime) => (
                <tr key={regime.id}>
                  <td>{regimeLabel(regime.id)}</td>
                  <td className="text-data">{pct(regime.ranking?.baselinePairwiseAccuracy ?? 0, 2)}</td>
                  <td className="text-data">{pct(regime.ranking?.candidatePairwiseAccuracy ?? 0, 2)}</td>
                  <td className="text-data">{pct(regime.ranking?.improvement ?? 0, 2)}</td>
                  <td className="text-data">{regime.ranking?.pairs.toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        }
      >
        <div
          className="ranking-chart"
          role="img"
          aria-label={`Pairwise ranking accuracy: ${rankingDescription}. The release gate is ${pct(minimumPairwiseAccuracy, 0)}.`}
        >
          {evaluated.map((regime) => {
            const metric = regime.ranking!;
            const start = Math.min(
              metric.baselinePairwiseAccuracy,
              metric.candidatePairwiseAccuracy,
            );
            const end = Math.max(
              metric.baselinePairwiseAccuracy,
              metric.candidatePairwiseAccuracy,
            );
            return (
              <div className="ranking-row" key={regime.id}>
                <span className="metric-label">{regimeLabel(regime.id)}</span>
                <span className="ranking-track" aria-hidden="true">
                  <i
                    className="ranking-gate"
                    style={{ left: `${position(minimumPairwiseAccuracy, rankingMin, rankingMax)}%` }}
                  />
                  <i
                    className="ranking-connector"
                    style={{
                      left: `${position(start, rankingMin, rankingMax)}%`,
                      width: `${position(end, rankingMin, rankingMax) - position(start, rankingMin, rankingMax)}%`,
                    }}
                  />
                  <i
                    className="ranking-baseline"
                    style={{ left: `${position(metric.baselinePairwiseAccuracy, rankingMin, rankingMax)}%` }}
                  />
                  <i
                    className="ranking-candidate"
                    style={{ left: `${position(metric.candidatePairwiseAccuracy, rankingMin, rankingMax)}%` }}
                  />
                </span>
                <strong className="text-data">{pct(metric.candidatePairwiseAccuracy, 2)}</strong>
              </div>
            );
          })}
          <div className="method-axis ranking-axis" aria-hidden="true">
            <span />
            <div>
              {ticks(rankingMin, rankingMax, 4).map((tick) => (
                <i key={tick} style={{ left: `${position(tick, rankingMin, rankingMax)}%` }}>
                  {pct(tick, 0)}
                </i>
              ))}
            </div>
            <span />
          </div>
          <div className="metric-legend">
            <span><i className="legend-baseline" />Baseline</span>
            <span><i className="legend-candidate" />V4.1</span>
            <span><i className="legend-gate" />{pct(minimumPairwiseAccuracy, 0)} gate</span>
          </div>
        </div>
      </Figure>

      <Figure
        title="Calibration improved while ECE stayed low"
        note="Brier score evaluates the probability forecast and is better when lower. ECE reports the remaining calibration gap."
        table={
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col">Regime</th>
                <th scope="col">Baseline Brier</th>
                <th scope="col">V4.1 Brier</th>
                <th scope="col">V4.1 ECE</th>
              </tr>
            </thead>
            <tbody>
              {evaluated.map((regime) => (
                <tr key={regime.id}>
                  <td>{regimeLabel(regime.id)}</td>
                  <td className="text-data">{regime.calibration?.baselineBrier.toFixed(3)}</td>
                  <td className="text-data">{regime.calibration?.candidateBrier.toFixed(3)}</td>
                  <td className="text-data">{regime.calibration?.candidateEce.toFixed(3)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        }
      >
        <div
          className="brier-chart"
          role="img"
          aria-label={`Probability calibration results: ${calibrationDescription}. Lower Brier score and expected calibration error are better.`}
        >
          {evaluated.map((regime) => {
            const metric = regime.calibration!;
            return (
              <div className="brier-group" key={regime.id}>
                <span className="metric-label">{regimeLabel(regime.id)}</span>
                <div>
                  <span className="brier-row">
                    <i>Baseline</i>
                    <span>
                      <b
                        className="brier-bar brier-bar-baseline"
                        style={{ width: `${position(metric.baselineBrier, brierMin, brierMax)}%` }}
                      />
                    </span>
                    <strong className="text-data">{metric.baselineBrier.toFixed(3)}</strong>
                  </span>
                  <span className="brier-row">
                    <i>V4.1</i>
                    <span>
                      <b
                        className="brier-bar brier-bar-candidate"
                        style={{ width: `${position(metric.candidateBrier, brierMin, brierMax)}%` }}
                      />
                    </span>
                    <strong className="text-data">{metric.candidateBrier.toFixed(3)}</strong>
                  </span>
                </div>
                <span className="brier-ece">
                  ECE <strong className="text-data">{metric.candidateEce.toFixed(3)}</strong>
                </span>
              </div>
            );
          })}
          <p className="chart-footnote text-data">
            Brier axis {brierMin.toFixed(2)} to {brierMax.toFixed(2)} · lower is better
          </p>
        </div>
      </Figure>
    </div>
  );
}

export function ControlChecksChart({ controls }: { controls: V4ControlResult[] }) {
  const intervalValues = controls.flatMap((control) => control.ci95);
  const min = Math.min(...intervalValues, 0);
  const max = Math.max(...intervalValues, 0);
  const padding = Math.max((max - min) * 0.12, 0.0001);
  const domainMin = min - padding;
  const domainMax = max + padding;
  const allPassed = controls.every(
    (control) => control.incrementalMaeGain <= 0 && control.passed,
  );
  const controlDescription = controls
    .map(
      (control) =>
        `${controlLabel(control.id)} on ${regimeLabel(control.regimeId)} ${control.incrementalMaeGain.toFixed(4)}`,
    )
    .join('; ');

  return (
    <Figure
      title="Corrupted thumbnail information did not improve the model"
      note="Incremental MAE gain relative to the matched comparator. A value at or below zero means the corrupted thumbnail signal did not help. Lines show 95% intervals."
      table={
        <table className="data-table">
          <thead>
            <tr>
              <th scope="col">Control</th>
              <th scope="col">Regime</th>
              <th scope="col">Incremental MAE gain</th>
              <th scope="col">95% interval</th>
              <th scope="col">Result</th>
            </tr>
          </thead>
          <tbody>
            {controls.map((control) => (
              <tr key={`${control.regimeId}-${control.id}`}>
                <td>{controlLabel(control.id)}</td>
                <td>{regimeLabel(control.regimeId)}</td>
                <td className="text-data">{control.incrementalMaeGain.toFixed(6)}</td>
                <td className="text-data">
                  {control.ci95[0].toFixed(6)} to {control.ci95[1].toFixed(6)}
                </td>
                <td>{control.passed ? 'Passed' : 'Failed'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      }
    >
      <div
        className="control-chart"
        role="img"
        aria-label={`${controls.length} negative-control checks compare corrupted thumbnail information with matched comparators: ${controlDescription}. ${allPassed ? 'Every point is at or below zero and every control passed.' : 'One or more controls did not pass.'}`}
      >
        {controls.map((control) => (
          <div className="control-row" key={`${control.regimeId}-${control.id}`}>
            <span className="control-label">
              <strong>{controlLabel(control.id)}</strong>
              <small>{regimeLabel(control.regimeId)}</small>
            </span>
            <span className="control-track" aria-hidden="true">
              <i
                className="control-zero"
                style={{ left: `${position(0, domainMin, domainMax)}%` }}
              />
              <i
                className="control-interval"
                style={{
                  left: `${position(control.ci95[0], domainMin, domainMax)}%`,
                  width: `${position(control.ci95[1], domainMin, domainMax) - position(control.ci95[0], domainMin, domainMax)}%`,
                }}
              />
              <i
                className="control-point"
                style={{ left: `${position(control.incrementalMaeGain, domainMin, domainMax)}%` }}
              />
            </span>
            <strong className="text-data">{control.incrementalMaeGain.toFixed(4)}</strong>
          </div>
        ))}
        <div className="method-axis control-axis" aria-hidden="true">
          <span />
          <div>
            <i style={{ left: `${position(domainMin, domainMin, domainMax)}%` }}>
              {domainMin.toFixed(4)}
            </i>
            <i style={{ left: `${position(0, domainMin, domainMax)}%` }}>0</i>
            <i style={{ left: `${position(domainMax, domainMin, domainMax)}%` }}>
              {domainMax.toFixed(4)}
            </i>
          </div>
          <span />
        </div>
      </div>
    </Figure>
  );
}

export function ReleasePath({
  release,
  model,
}: {
  release: V4MethodArtifacts['release'];
  model: V4MethodArtifacts['model'];
}) {
  const outputs = [
    ['Relative lift', release.outputs.relativeLift],
    ['Class probabilities', release.outputs.classificationProbability],
    ['Candidate ranking', release.outputs.performanceRanking],
  ] as const;
  return (
    <figure className="method-diagram release-path">
      <figcaption>
        <strong>A prediction reaches the interface only through the release contract</strong>
        <span>A failed check removes the claim while leaving measurement available.</span>
      </figcaption>
      <ol>
        <li>
          <span>01</span>
          <div>
            <strong>Both evaluations pass</strong>
            <small>Unseen channels and future uploads</small>
          </div>
        </li>
        <li>
          <span>02</span>
          <div>
            <strong>Bundle identity verifies</strong>
            <small>Schema, version, path, and SHA-256</small>
          </div>
        </li>
        <li>
          <span>03</span>
          <div>
            <strong>Live coverage passes</strong>
            <small>
              {pct(model.minimumHistoryCoverage, 0)} history and at least{' '}
              {pct(model.minimumFeatureCoverage, 0)} total features
            </small>
          </div>
        </li>
        <li>
          <span>04</span>
          <div>
            <strong>Outputs become visible</strong>
            <small>No fallback or environment override</small>
          </div>
        </li>
      </ol>
      <div className="release-output-row">
        {outputs.map(([label, output]) => (
          <span key={label}>
            <strong>{output.available ? 'Available' : 'Withheld'}</strong>
            {label}
          </span>
        ))}
      </div>
      <p className="release-artifact text-data">
        Model {release.inferenceBundle.modelVersion} · {release.inferenceBundle.schemaVersion} ·{' '}
        SHA {release.inferenceBundle.sha256.slice(0, 12)}…
      </p>
    </figure>
  );
}
