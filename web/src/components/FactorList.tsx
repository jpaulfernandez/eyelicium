import React from 'react';
import type { Factor } from '../lib/api';

/**
 * "What's working for this" / "What's working against this".
 *
 * The bar shows each measurement's weight *relative to the others in the same
 * list*, not an absolute effect size — it answers "which of these mattered
 * most", which is the only comparison the underlying numbers support.
 */
export function FactorList({
  factors,
  tone,
  emptyMessage,
}: {
  factors: Factor[];
  tone: 'good' | 'bad';
  emptyMessage: string;
}) {
  if (factors.length === 0) {
    return <p className="text-16 text-mute">{emptyMessage}</p>;
  }

  const largest = Math.max(...factors.map((f) => f.impact), 0.0001);

  return (
    <ul className="factor-list">
      {factors.map((factor) => (
        <li key={factor.feature} className="factor-row">
          <span className="factor-value text-data">{factor.display_value}</span>
          <span style={{ flex: 1 }}>
            <span className="text-16">{factor.detail}</span>
            <span className="impact-track" aria-hidden="true">
              <span
                className={`impact-fill impact-${tone}`}
                style={{ width: `${Math.round((factor.impact / largest) * 100)}%` }}
              />
            </span>
          </span>
        </li>
      ))}
    </ul>
  );
}

/** Side-by-side advantages for the compare view. */
export function AdvantageList({
  advantages,
  emptyMessage,
}: {
  advantages: { feature: string; label: string; a_value: string; b_value: string; impact: number; detail: string }[];
  emptyMessage: string;
}) {
  if (advantages.length === 0) {
    return <p className="text-16 text-mute">{emptyMessage}</p>;
  }

  const largest = Math.max(...advantages.map((a) => a.impact), 0.0001);

  return (
    <ul className="factor-list">
      {advantages.map((advantage) => (
        <li key={advantage.feature} className="factor-row">
          <span style={{ flex: 1 }}>
            <span className="text-16">{advantage.detail}</span>
            <span className="text-14 text-mute" style={{ display: 'block', marginTop: '2px' }}>
              A: {advantage.a_value} · B: {advantage.b_value}
            </span>
            <span className="impact-track" aria-hidden="true">
              <span
                className="impact-fill impact-good"
                style={{ width: `${Math.round((advantage.impact / largest) * 100)}%` }}
              />
            </span>
          </span>
        </li>
      ))}
    </ul>
  );
}
