import fs from 'fs';
import path from 'path';

/**
 * Evaluation numbers loaded from the sealed training artifacts.
 *
 * Everything here is produced by scripts/train_model.py and measured
 * out-of-fold with channel-grouped splits. There are deliberately no fallback
 * constants: if the artifacts are missing, pages say so rather than showing
 * numbers no measurement stands behind.
 */
export interface ReleaseMetrics {
  modelVersion: string;
  trainedAt: string | null;
  /** Mean of per-channel AUCs — the statistic the release gate is defined on. */
  macroChannelAuc: number;
  macroChannelAucCi95: [number, number];
  pooledAuc: number;
  pairwiseAccuracy: number;
  pairwiseComparisons: number;
  calibratedBrierScore: number;
  totalChannels: number;
  totalVideos: number;
  featureCount: number;
  ablations: { imageOnly: number; titleOnly: number };
  /** Pooled AUC of the estimator that was not selected, kept for comparison. */
  lightgbmAuc: number;
  /** Signed standardised coefficients of the fitted model, largest first. */
  featureImportance: FeatureWeight[];
  releaseStatus: string;
  candidateScoringEnabled: boolean;
  pairwiseCompareEnabled: boolean;
  gates: GateSummary[];
  permutation: { mean: number; p99: number; observed: number; passes: boolean } | null;
  channelsAboveChance: number;
  channelsEvaluated: number;
  /** Brier score of always predicting the base rate — what the model has to beat. */
  constantPriorBrier: number | null;
}

export interface FeatureWeight {
  feature: string;
  weight: number;
}

export interface GateSummary {
  id: string;
  name: string;
  passed: boolean;
  criterion: string;
}

const GATE_NAMES: Record<string, string> = {
  G5_label_permutation: 'G5 — label permutation',
  G6_predictive_utility: 'G6 — predictive utility',
  G8_calibration: 'G8 — calibration',
  G9_pairwise: 'G9 — pairwise',
};

function readJson(filePath: string): Record<string, any> | null {
  try {
    return JSON.parse(fs.readFileSync(filePath, 'utf-8'));
  } catch {
    return null;
  }
}

/** Load evaluation numbers from artifacts/ (repo root sits one level above web/). */
export function loadReleaseMetrics(): ReleaseMetrics | null {
  const artifactsDir = path.resolve(process.cwd(), '..', 'artifacts');
  const metrics = readJson(path.join(artifactsDir, 'models', 'metrics.json'));
  const gateResults = readJson(path.join(artifactsDir, 'reports', 'gate-results.json'));

  if (!metrics || !gateResults) return null;

  const gates: GateSummary[] = Object.entries(GATE_NAMES)
    .filter(([id]) => gateResults[id] && gateResults[id].evaluated !== false)
    .map(([id, name]) => ({
      id,
      name,
      passed: Boolean(gateResults[id].pass),
      criterion: gateResults[id].criterion ?? permutationCriterion(gateResults[id]),
    }));

  const permutationGate = gateResults.G5_label_permutation;

  return {
    modelVersion: metrics.model_version ?? 'unknown',
    trainedAt: typeof metrics.trained_at === 'string' ? metrics.trained_at.slice(0, 10) : null,
    macroChannelAuc: metrics.macro_channel_auc,
    macroChannelAucCi95: metrics.macro_channel_auc_ci95,
    pooledAuc: metrics.auc,
    pairwiseAccuracy: metrics.pairwise_accuracy,
    pairwiseComparisons: metrics.pairwise_comparisons,
    calibratedBrierScore: metrics.calibrated_brier_score,
    totalChannels: metrics.n_channels,
    totalVideos: metrics.n_videos,
    featureCount: metrics.n_features,
    ablations: {
      imageOnly: metrics.ablations?.image_only?.auc ?? 0,
      titleOnly: metrics.ablations?.title_only?.auc ?? 0,
    },
    lightgbmAuc: metrics.lightgbm_auc,
    featureImportance: Array.isArray(metrics.feature_importance) ? metrics.feature_importance : [],
    releaseStatus: gateResults.release_status ?? 'UNKNOWN',
    candidateScoringEnabled: Boolean(gateResults.candidate_scoring_enabled),
    pairwiseCompareEnabled: Boolean(gateResults.pairwise_compare_enabled),
    gates,
    permutation: permutationGate?.evaluated
      ? {
          mean: permutationGate.permutation_mean,
          p99: permutationGate.permutation_p99,
          observed: permutationGate.observed_macro_auc,
          passes: Boolean(permutationGate.pass),
        }
      : null,
    channelsAboveChance: gateResults.channels_above_chance ?? 0,
    channelsEvaluated: gateResults.channels_evaluated ?? 0,
    constantPriorBrier: gateResults.constant_prior_brier_score ?? null,
  };
}

function permutationCriterion(gate: Record<string, any>): string {
  return `observed macro AUC above the 99th percentile of ${gate.runs} shuffled refits`;
}
