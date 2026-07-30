import Link from 'next/link';
import React from 'react';
import {
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  Monitor,
  Smartphone,
  Sparkles,
} from 'lucide-react';
import type {
  AttentionCompareResponse,
  AttentionDeviceScore,
  AttentionPairDevice,
  AttentionScoreResponse,
} from '../../lib/api';
import { ATTENTION_STUDY } from '../../lib/attentionStudy';

function confidenceCopy(confidence: 'low' | 'very_low'): string {
  return confidence === 'very_low' ? 'Very low confidence' : 'Lower confidence';
}

function signalCopy(band: AttentionDeviceScore['band']) {
  if (band === 'stronger_signal') return 'Strong first-look signal';
  if (band === 'weaker_signal') return 'Needs a stronger hook';
  return 'Solid middle-range signal';
}

function attentionHeadline(result: AttentionScoreResponse) {
  const bands = [result.mobile.band, result.desktop.band];
  if (bands.every((band) => band === 'stronger_signal')) {
    return 'Hooray! Your thumbnail scored strongly in our attention test.';
  }
  if (bands.includes('stronger_signal')) {
    return 'Nice! Your thumbnail has a strong first-look signal.';
  }
  if (bands.every((band) => band === 'weaker_signal')) {
    return 'Your thumbnail needs a stronger first-look hook.';
  }
  return 'Good start! Your thumbnail has a solid first-look signal.';
}

function attentionContext(result: AttentionScoreResponse) {
  if (result.mobile.band === result.desktop.band) {
    return `The mobile and desktop results tell a similar story: ${signalCopy(
      result.mobile.band,
    ).toLowerCase()}.`;
  }
  return 'Mobile and desktop viewers may notice this thumbnail differently, so review both results below.';
}

function DeviceScore({
  result,
  icon,
  label,
  referenceLabel,
}: {
  result: AttentionDeviceScore;
  icon: React.ReactNode;
  label: string;
  referenceLabel: string;
}) {
  const roundedScore = Math.round(result.score);
  const comparisonGroup =
    referenceLabel.toLowerCase() === 'all study categories'
      ? 'all thumbnails in the study'
      : `${referenceLabel.toLowerCase()} thumbnails in the study`;

  return (
    <article className="attention-device-score">
      <header>
        {icon}
        <div>
          <span>{label}</span>
          <small>{signalCopy(result.band)}</small>
        </div>
        <strong>{roundedScore}</strong>
      </header>

      <div
        className="attention-score-rail"
        role="img"
        aria-label={`${label} first-look signal ${Math.round(result.score)} out of 100, with an early uncertainty range from ${Math.round(result.interval[0])} to ${Math.round(result.interval[1])}.`}
      >
        <span aria-hidden="true">
          <i
            className="attention-score-interval"
            style={{
              left: `${result.interval[0]}%`,
              width: `${Math.max(1, result.interval[1] - result.interval[0])}%`,
            }}
          />
          <i
            className="attention-score-point"
            style={{ left: `${result.score}%` }}
          />
        </span>
        <small>Less like often-selected thumbnails</small>
        <small>More like often-selected thumbnails</small>
      </div>

      <p className="attention-rank-explanation">
        <strong>{roundedScore} is a comparison rank.</strong>{' '}
        Compared with {comparisonGroup}, this looks more like the ones people
        noticed first than about {roundedScore} in 100.
      </p>
      {result.drivers.length > 0 && (
        <div className="attention-driver-reading">
          <div>
            <strong>What moved the score</strong>
            <p>
              Moved up means the trait added to this result. Moved down means it
              reduced it.
            </p>
          </div>
          <ul>
            {result.drivers.map((driver) => {
              const supports = driver.direction === 'supports';
              return (
                <li
                  key={driver.feature}
                  className={supports ? 'supports' : 'limits'}
                >
                  <span className="attention-driver-movement">
                    {supports ? (
                      <ArrowUpRight aria-hidden="true" size={15} />
                    ) : (
                      <ArrowDownRight aria-hidden="true" size={15} />
                    )}
                    {supports ? 'Moved score up' : 'Moved score down'}
                  </span>
                  <strong>{driver.label}</strong>
                  <p>{driver.sentence}</p>
                </li>
              );
            })}
          </ul>
        </div>
      )}
      <div className="attention-recommendation">
        <strong>Try next</strong>
        <p>{result.recommendation}</p>
      </div>
    </article>
  );
}

function PairDevice({
  result,
  icon,
  label,
}: {
  result: AttentionPairDevice;
  icon: React.ReactNode;
  label: string;
}) {
  return (
    <article className="attention-pair-score">
      <header>
        {icon}
        <div>
          <span>{label}</span>
          <small>{confidenceCopy(result.confidence)}</small>
        </div>
      </header>
      <h3>{result.headline}</h3>
      <div
        className="attention-pair-values"
        aria-label={`${label}: A scores ${Math.round(result.score_a)} and B scores ${Math.round(result.score_b)} on the early first-look signal.`}
      >
        <div>
          <span>A</span>
          <strong>{Math.round(result.score_a)}</strong>
        </div>
        <div>
          <span>B</span>
          <strong>{Math.round(result.score_b)}</strong>
        </div>
      </div>
      {result.reasons.length > 0 && (
        <ul>
          {result.reasons.map((reason) => (
            <li key={reason}>{reason}</li>
          ))}
        </ul>
      )}
      <p className="attention-pair-advice">{result.recommendation}</p>
    </article>
  );
}

export function AttentionReadiness({
  comparison = false,
  result = null,
  comparisonResult = null,
  error = null,
}: {
  comparison?: boolean;
  result?: AttentionScoreResponse | null;
  comparisonResult?: AttentionCompareResponse | null;
  error?: string | null;
}) {
  const { mobile, desktop } = ATTENTION_STUDY.protocols;

  if (comparisonResult) {
    return (
      <section
        className="attention-readiness has-result"
        aria-labelledby="attention-readiness-title"
      >
        <div className="attention-readiness-heading">
          <div>
            <span className="eyebrow">First-look attention</span>
            <h2 id="attention-readiness-title">Which draft does the model lean toward?</h2>
          </div>
          <span className="attention-status is-live">Human-choice model</span>
        </div>
        <p className="attention-why">
          Both drafts were compared using visual patterns learned from human
          first-look choices. The title is not used here.
        </p>
        <div className="attention-pair-grid">
          <PairDevice
            result={comparisonResult.mobile}
            icon={<Smartphone aria-hidden="true" />}
            label="Mobile feed"
          />
          <PairDevice
            result={comparisonResult.desktop}
            icon={<Monitor aria-hidden="true" />}
            label="Desktop feed"
          />
        </div>
        <div className="attention-next">
          <Sparkles aria-hidden="true" />
          <p>
            <strong>Keep in mind:</strong> this is a first-look lean, not
            a predicted click rate or a promise that one draft will perform better.
          </p>
          <Link href="/findings">See the study evidence</Link>
        </div>
      </section>
    );
  }

  if (result) {
    return (
      <section
        className="attention-readiness attention-report-section has-result"
        aria-labelledby="attention-readiness-title"
      >
        <header className="creator-report-heading">
          <span className="report-section-label">Attention test</span>
          <h2 id="attention-readiness-title" tabIndex={-1}>
            {attentionHeadline(result)}
          </h2>
          <p>{attentionContext(result)}</p>
        </header>
        <div className="attention-score-grid">
          <DeviceScore
            result={result.mobile}
            icon={<Smartphone aria-hidden="true" />}
            label="Mobile feed"
            referenceLabel={result.reference.label}
          />
          <DeviceScore
            result={result.desktop}
            icon={<Monitor aria-hidden="true" />}
            label="Desktop feed"
            referenceLabel={result.reference.label}
          />
        </div>
      </section>
    );
  }

  if (!comparison) {
    return (
      <section
        className="attention-readiness attention-report-section"
        aria-labelledby="attention-readiness-title"
      >
        <header className="creator-report-heading">
          <span className="report-section-label">Attention test</span>
          <h2 id="attention-readiness-title" tabIndex={-1}>
            We could not show the attention result this time.
          </h2>
          <p>Try it again in a moment. Your other results are ready below.</p>
        </header>
      </section>
    );
  }

  return (
    <section className="attention-readiness" aria-labelledby="attention-readiness-title">
      <div className="attention-readiness-heading">
        <div>
          <span className="eyebrow">First-look attention</span>
          <h2 id="attention-readiness-title">
            The attention test could not be shown
          </h2>
        </div>
        <span className="attention-status">Temporarily unavailable</span>
      </div>

      <p className="attention-why">
        <strong>What happened:</strong>{' '}
        {error ??
          'The attention model did not return a result. The design review below is still available.'}
      </p>

      <div className="device-readiness" aria-label="Attention test protocols">
        <article>
          <Smartphone aria-hidden="true" />
          <div>
            <span>Mobile feed</span>
            <strong>Choice among 10 thumbnails</strong>
          </div>
        </article>
        <article>
          <Monitor aria-hidden="true" />
          <div>
            <span>Desktop feed</span>
            <strong>Choice among 20 thumbnails</strong>
          </div>
        </article>
      </div>

      <div className="attention-next">
        <AlertTriangle aria-hidden="true" />
        <p>
          <strong>Still useful:</strong>{' '}
          {comparison
            ? 'The fixed design checks below still compare A and B.'
            : 'The fixed design, channel, and category checks below still completed.'}
        </p>
        <Link href="/methodology">How we built the tests</Link>
      </div>
    </section>
  );
}
