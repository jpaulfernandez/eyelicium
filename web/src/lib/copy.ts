/**
 * Standardized product language for measurement-first v4.
 *
 * Vocabulary used consistently across every page:
 * - "channel baseline"  — the channel's own recent long-form uploads we measure against
 * - "lineup"            — those uploads ordered from weaker to stronger performance signal
 * - "candidate"         — the thumbnail + title the user is testing
 * - "percentile band"   — the estimated range where the candidate lands in the lineup
 * - "confidence"        — high / moderate / low, based on interval width and familiarity
 * - "no call"           — the model abstains rather than guessing
 */

export const REQUIRED_CAVEAT =
  'Public views are an associational proxy, not click-through rate or a causal effect. ' +
  'Rubric values never substitute for predicted performance.';

export const COMPARE_CAVEAT =
  'A model preference, not a guarantee of video performance.';

export const CONFIDENCE_EXPLANATION: Record<string, { label: string; detail: string }> = {
  high: {
    label: 'High confidence',
    detail:
      'The estimate falls in a narrow band and this thumbnail looks similar to what the model saw in training.',
  },
  moderate: {
    label: 'Moderate confidence',
    detail:
      'A typical result. Treat the percentile band as a range, not a point estimate.',
  },
  low: {
    label: 'Low confidence',
    detail:
      'The estimate band is wide, or this thumbnail is unusual compared to what the model was trained on. Read it as a rough hint only.',
  },
};

/** Human sentence for a ruler position, e.g. "stronger than 22 of the 30 recent uploads we sampled". */
export function positionSentence(below: number, total: number): string {
  return `Estimated to land above ${below} of the ${total} recent uploads we sampled from this channel.`;
}

export function percentileSentence(interval: [number, number]): string {
  const [lo, hi] = interval;
  return lo === hi
    ? `Around the ${ordinal(lo)} percentile of this channel's recent uploads.`
    : `Somewhere between the ${ordinal(lo)} and ${ordinal(hi)} percentile of this channel's recent uploads.`;
}

function ordinal(n: number): string {
  const rem10 = n % 10;
  const rem100 = n % 100;
  if (rem10 === 1 && rem100 !== 11) return `${n}st`;
  if (rem10 === 2 && rem100 !== 12) return `${n}nd`;
  if (rem10 === 3 && rem100 !== 13) return `${n}rd`;
  return `${n}th`;
}
