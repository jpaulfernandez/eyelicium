import fs from 'fs';
import path from 'path';

export interface V4ReleaseOutput {
  available: boolean;
  reason: string;
}

export interface V4EvaluationRegime {
  id: string;
  evaluated: boolean;
  passed: boolean;
  reason: string;
  rows: number;
  channels: number;
  regression: {
    baselineMae: number;
    candidateMae: number;
    relativeImprovement: number;
    ci95: [number, number];
  } | null;
  ranking: {
    baselinePairwiseAccuracy: number;
    candidatePairwiseAccuracy: number;
    improvement: number;
    improvementCi95: [number, number];
    pairs: number;
  } | null;
  calibration: {
    baselineBrier: number;
    candidateBrier: number;
    candidateEce: number;
  } | null;
  /** Retained for the existing compact release summary. */
  maeImprovement: number | null;
  /** Retained for the existing compact release summary. */
  pairwiseAccuracy: number | null;
  /** Retained for the existing compact release summary. */
  ece: number | null;
}

export interface V4ReleaseArtifact {
  schemaVersion: string;
  experimentStatus: string;
  evaluatedAt: string | null;
  evaluationAsOf: string | null;
  rows: number;
  channels: number;
  regimes: V4EvaluationRegime[];
  outputs: {
    relativeLift: V4ReleaseOutput;
    classificationProbability: V4ReleaseOutput;
    performanceRanking: V4ReleaseOutput;
  };
  ablations: unknown[];
  selectedModel: string | null;
  inferenceBundle: {
    published: boolean;
    artifact: string;
    sha256: string;
    schemaVersion: string;
    modelVersion: string;
  };
}

export interface RubricWeight {
  label: string;
  weight: number;
}

export interface CorpusDisagreement {
  feature: string;
  researchDirection: 'higher' | 'lower';
  corpusDirection: 'higher' | 'lower';
  univariateMacroAuc: number;
}

export interface V4ModelAblation {
  id: string;
  features: number;
  primaryMeanMae: number;
  primaryStandardError: number | null;
  secondaryMeanMae: number;
  selected: boolean;
}

export interface V4ControlResult {
  regimeId: string;
  id: string;
  incrementalMaeGain: number;
  ci95: [number, number];
  passed: boolean;
}

export interface V4MethodArtifacts {
  release: V4ReleaseArtifact;
  thumbnailCount: number;
  rubricWeights: RubricWeight[];
  corpusDisagreements: CorpusDisagreement[];
  target: {
    formula: string;
    publicMetric: string;
    minimumPriorUploads: number;
    maximumPriorUploads: number;
    minimumAgeDays: number;
    minimumDurationSeconds: number;
    underperformBelowRatio: number;
    outperformAboveRatio: number;
    folds: number;
  };
  model: {
    version: string;
    estimator: string;
    selectedModel: string;
    featureCount: number;
    featureFamilies: Array<{
      id: string;
      count: number;
    }>;
    minimumFeatureCoverage: number;
    minimumHistoryCoverage: number;
    priorOutcomeWindow: number;
    relativeThumbnailWindow: number;
    history: {
      kind: string;
      alpha: number;
      weight: number;
    };
    adaptive: {
      kind: string;
      objective: string;
      estimators: number;
      learningRate: number;
      maxDepth: number;
      leaves: number;
      minimumChildSamples: number;
      l1: number;
      l2: number;
      columnSample: number;
      weight: number;
    };
  };
  modelAblations: V4ModelAblation[];
  controls: V4ControlResult[];
  gates: {
    minimumMaeImprovement: number;
    minimumPairwiseAccuracy: number;
    minimumPairwiseImprovement: number;
    maximumEce: number;
  };
  v3StructuralArms: Array<{
    name: string;
    features: number;
    macroChannelAuc: number;
  }>;
  v3StructuralDelta: {
    observed: number;
    ci95: [number, number];
    passed: boolean;
  };
  replication: {
    focalFeatures: Array<{
      feature: string;
      univariateMacroAuc: number;
      corpusDirection: 'higher' | 'lower';
    }>;
    faceCountAuc: number;
    textAreaAuc: number;
    textHeightAuc: number;
    templateVariation: {
      lowAuc: number;
      middleAuc: number;
      highAuc: number;
      difference: number;
      ci95: [number, number];
    } | null;
  };
}

function repoPath(...parts: string[]): string {
  return path.resolve(process.cwd(), '..', ...parts);
}

function readJson(filePath: string): Record<string, any> | null {
  try {
    return JSON.parse(fs.readFileSync(filePath, 'utf-8'));
  } catch {
    return null;
  }
}

function readText(filePath: string): string | null {
  try {
    return fs.readFileSync(filePath, 'utf-8');
  } catch {
    return null;
  }
}

function yamlNumber(source: string, key: string): number | null {
  const match = source.match(new RegExp(`^\\s*${key}:\\s*([0-9.]+)\\s*$`, 'm'));
  return match ? Number(match[1]) : null;
}

function yamlString(source: string, key: string): string | null {
  const match = source.match(
    new RegExp(`^\\s*${key}:\\s*["']?([^"'\\n]+)["']?\\s*$`, 'm'),
  );
  return match ? match[1].trim() : null;
}

function numberPair(value: unknown): [number, number] | null {
  if (
    !Array.isArray(value) ||
    value.length !== 2 ||
    typeof value[0] !== 'number' ||
    typeof value[1] !== 'number'
  ) {
    return null;
  }
  return [value[0], value[1]];
}

function mean(values: unknown): number {
  if (!Array.isArray(values) || values.length === 0) return Number.NaN;
  const numbers = values.filter((value): value is number => typeof value === 'number');
  return numbers.length === values.length
    ? numbers.reduce((total, value) => total + value, 0) / numbers.length
    : Number.NaN;
}

export function loadV4MethodArtifacts(): V4MethodArtifacts | null {
  const releaseRaw = readJson(repoPath('artifacts', 'v4', 'release.json'));
  const inferenceRaw = readJson(repoPath('artifacts', 'v4', 'inference-bundle.json'));
  const structuralRaw = readJson(repoPath('artifacts', 'diagnostics', 'structural.json'));
  const channelSegmentsRaw = readJson(
    repoPath('artifacts', 'diagnostics', 'channel-segments.json'),
  );
  const rubricYaml = readText(repoPath('config', 'v4', 'rubric.yaml'));
  const empiricalYaml = readText(repoPath('config', 'v4', 'empirical.yaml'));
  if (!releaseRaw || !inferenceRaw || !structuralRaw || !rubricYaml || !empiricalYaml) {
    return null;
  }

  const rubricWeights: RubricWeight[] = [];
  const weightPattern = /^\s{4}label:\s*"([^"]+)"\s*\n\s{4}weight:\s*([0-9.]+)\s*$/gm;
  let weightMatch = weightPattern.exec(rubricYaml);
  while (weightMatch) {
    const match = weightMatch;
    rubricWeights.push({ label: match[1], weight: Number(match[2]) });
    weightMatch = weightPattern.exec(rubricYaml);
  }

  const corpusDirections = new Map<string, { direction: 'higher' | 'lower'; auc: number }>();
  for (const row of structuralRaw.univariate_structural ?? []) {
    corpusDirections.set(row.feature, {
      direction: row.higher_is_better ? 'higher' : 'lower',
      auc: row.univariate_macro_auc,
    });
  }
  const featureSignal = (feature: string) => {
    const signal = corpusDirections.get(feature);
    if (!signal) throw new Error(`Missing structural result for ${feature}`);
    return {
      feature,
      univariateMacroAuc: signal.auc,
      corpusDirection: signal.direction,
    };
  };
  const focalFeatureNames = [
    'sal_gini',
    'fg_boundary_concentration',
    'sal_blob_count',
    'sal_top_blob_frac',
    'sal_second_blob_ratio',
    'fg_delta_lightness',
    'fg_delta_e76',
  ];
  const variationSegment = channelSegmentsRaw?.segments?.find(
    (segment: Record<string, any>) => segment.variable === 'template_variance',
  );
  const corpusDisagreements: CorpusDisagreement[] = [];
  const subfeaturePattern = /-\s*\{key:\s*([^,]+),\s*direction:\s*(higher|lower)[^}]*\}/g;
  const seen = new Set<string>();
  let subfeatureMatch = subfeaturePattern.exec(rubricYaml);
  while (subfeatureMatch) {
    const match = subfeatureMatch;
    const feature = match[1].trim();
    const researchDirection = match[2] as 'higher' | 'lower';
    const corpus = corpusDirections.get(feature);
    if (corpus && corpus.direction !== researchDirection && !seen.has(feature)) {
      seen.add(feature);
      corpusDisagreements.push({
        feature,
        researchDirection,
        corpusDirection: corpus.direction,
        univariateMacroAuc: corpus.auc,
      });
    }
    subfeatureMatch = subfeaturePattern.exec(rubricYaml);
  }

  const regimes: V4EvaluationRegime[] = Object.entries(releaseRaw.regimes ?? {}).map(
    ([id, row]: [string, any]) => {
      const regressionRaw = row.metrics?.regression;
      const rankingRaw = row.metrics?.ranking;
      const calibrationRaw = row.metrics?.calibration;
      const regressionCi = numberPair(regressionRaw?.ci95);
      const rankingCi = numberPair(rankingRaw?.improvement?.ci95);
      const regression =
        typeof regressionRaw?.baseline_mae === 'number' &&
        typeof regressionRaw?.candidate_mae === 'number' &&
        typeof regressionRaw?.relative_improvement === 'number' &&
        regressionCi
          ? {
              baselineMae: regressionRaw.baseline_mae,
              candidateMae: regressionRaw.candidate_mae,
              relativeImprovement: regressionRaw.relative_improvement,
              ci95: regressionCi,
            }
          : null;
      const ranking =
        typeof rankingRaw?.baseline_pairwise_accuracy === 'number' &&
        typeof rankingRaw?.candidate_pairwise_accuracy === 'number' &&
        typeof rankingRaw?.improvement?.improvement === 'number' &&
        typeof rankingRaw?.candidate_pairs === 'number' &&
        rankingCi
          ? {
              baselinePairwiseAccuracy: rankingRaw.baseline_pairwise_accuracy,
              candidatePairwiseAccuracy: rankingRaw.candidate_pairwise_accuracy,
              improvement: rankingRaw.improvement.improvement,
              improvementCi95: rankingCi,
              pairs: rankingRaw.candidate_pairs,
            }
          : null;
      const calibration =
        typeof calibrationRaw?.baseline_brier === 'number' &&
        typeof calibrationRaw?.candidate_brier === 'number' &&
        typeof calibrationRaw?.candidate_ece === 'number'
          ? {
              baselineBrier: calibrationRaw.baseline_brier,
              candidateBrier: calibrationRaw.candidate_brier,
              candidateEce: calibrationRaw.candidate_ece,
            }
          : null;
      return {
        id,
        evaluated: Boolean(row.evaluated),
        passed: Boolean(row.passed),
        reason: String(row.reason ?? ''),
        rows: Number(row.metrics?.rows ?? 0),
        channels: Number(row.metrics?.channels ?? 0),
        regression,
        ranking,
        calibration,
        maeImprovement: regression?.relativeImprovement ?? null,
        pairwiseAccuracy: ranking?.candidatePairwiseAccuracy ?? null,
        ece: calibration?.candidateEce ?? null,
      };
    },
  );
  const output = (id: string): V4ReleaseOutput => ({
    available: Boolean(releaseRaw.outputs?.[id]?.available),
    reason: String(releaseRaw.outputs?.[id]?.reason ?? 'No release decision was recorded.'),
  });

  const thumbnailCount = yamlNumber(rubricYaml, 'thumbnail_count');
  const targetFormula = yamlString(empiricalYaml, 'formula');
  const publicMetric = yamlString(empiricalYaml, 'public_metric');
  const minimumPriorUploads = yamlNumber(empiricalYaml, 'minimum_prior_uploads');
  const maximumPriorUploads = yamlNumber(empiricalYaml, 'maximum_prior_uploads');
  const minimumAgeDays = yamlNumber(empiricalYaml, 'minimum_age_days');
  const minimumDurationSeconds = yamlNumber(empiricalYaml, 'minimum_duration_seconds');
  const underperformBelowRatio = yamlNumber(empiricalYaml, 'underperform_below_ratio');
  const outperformAboveRatio = yamlNumber(empiricalYaml, 'outperform_above_ratio');
  const folds = yamlNumber(empiricalYaml, 'folds');
  const minimumMaeImprovement = yamlNumber(empiricalYaml, 'minimum_mae_improvement');
  const minimumPairwiseAccuracy = yamlNumber(empiricalYaml, 'minimum_pairwise_accuracy');
  const minimumPairwiseImprovement = yamlNumber(
    empiricalYaml,
    'minimum_improvement_over_baseline',
  );
  const maximumEce = yamlNumber(empiricalYaml, 'maximum_ece');
  if (
    thumbnailCount === null ||
    targetFormula === null ||
    publicMetric === null ||
    minimumPriorUploads === null ||
    maximumPriorUploads === null ||
    minimumAgeDays === null ||
    minimumDurationSeconds === null ||
    underperformBelowRatio === null ||
    outperformAboveRatio === null ||
    folds === null ||
    minimumMaeImprovement === null ||
    minimumPairwiseAccuracy === null ||
    minimumPairwiseImprovement === null ||
    maximumEce === null
  ) return null;

  const selectedRaw = releaseRaw.selected_model ?? {};
  const modelSettings = selectedRaw.model_settings ?? {};
  const historySettings = modelSettings.history_estimator ?? {};
  const adaptiveSettings = modelSettings.adaptive_estimator ?? {};
  const selectedModel = String(
    selectedRaw.ablation ?? 'adaptive_history_plus_relative_thumbnail',
  );
  const oneStandardErrorModels = selectedRaw.one_standard_error?.models ?? {};
  const modelAblations: V4ModelAblation[] = (releaseRaw.ablations ?? [])
    .map((ablation: Record<string, any>) => {
      const selection = oneStandardErrorModels[ablation.name] ?? {};
      return {
        id: String(ablation.name),
        features: Number(ablation.features),
        primaryMeanMae:
          typeof selection.mean_mae === 'number'
            ? selection.mean_mae
            : mean(ablation.primary_fold_mae),
        primaryStandardError:
          typeof selection.standard_error === 'number' ? selection.standard_error : null,
        secondaryMeanMae: mean(ablation.secondary_fold_mae),
        selected: ablation.name === selectedModel,
      };
    })
    .filter(
      (ablation: V4ModelAblation) =>
        Number.isFinite(ablation.primaryMeanMae) &&
        Number.isFinite(ablation.secondaryMeanMae),
    );
  const selectedAblation = modelAblations.find((ablation) => ablation.selected);
  if (!selectedAblation) return null;
  const adaptiveFeatureNames = Array.isArray(inferenceRaw.adaptive_component?.feature_names)
    ? inferenceRaw.adaptive_component.feature_names.map(String)
    : [];
  const minimumFeatureCoverage = Number(inferenceRaw.minimum_feature_coverage);
  const minimumHistoryCoverage = Number(inferenceRaw.minimum_history_coverage);
  if (
    !Number.isFinite(minimumFeatureCoverage) ||
    !Number.isFinite(minimumHistoryCoverage)
  ) return null;
  if (adaptiveFeatureNames.length !== selectedAblation.features) return null;
  const featureFamilies = [
    { id: 'history', prefix: 'history.' },
    { id: 'duration', prefix: 'duration.' },
    { id: 'prior_performance', prefix: 'prior_performance.' },
    { id: 'relative_measurements', prefix: 'relative.raw.' },
    { id: 'relative_summary', prefix: 'relative_thumbnail.' },
  ].map(({ id, prefix }) => ({
    id,
    count: adaptiveFeatureNames.filter((name: string) => name.startsWith(prefix)).length,
  }));
  if (featureFamilies.reduce((total, family) => total + family.count, 0) !== selectedAblation.features) {
    return null;
  }

  const controls: V4ControlResult[] = Object.entries(releaseRaw.controls ?? {}).flatMap(
    ([regimeId, regimeControls]: [string, any]) =>
      Object.entries(regimeControls ?? {}).flatMap(
        ([id, result]: [string, any]) => {
          const ci95 = numberPair(result.ci95);
          if (typeof result.incremental_mae_gain !== 'number' || !ci95) return [];
          return [
            {
              regimeId,
              id,
              incrementalMaeGain: result.incremental_mae_gain,
              ci95,
              passed: Boolean(result.removes_gain),
            },
          ];
        },
      ),
  );
  const bundleRaw = releaseRaw.inference_bundle ?? {};

  return {
    release: {
      schemaVersion: String(releaseRaw.schema_version),
      experimentStatus: String(releaseRaw.experiment_status),
      evaluatedAt: releaseRaw.evaluated_at ?? null,
      evaluationAsOf: releaseRaw.evaluation_as_of ?? null,
      rows: Number(releaseRaw.rows),
      channels: Number(releaseRaw.channels),
      regimes,
      outputs: {
        relativeLift: output('relative_lift'),
        classificationProbability: output('classification_probability'),
        performanceRanking: output('performance_ranking'),
      },
      ablations: Array.isArray(releaseRaw.ablations) ? releaseRaw.ablations : [],
      selectedModel,
      inferenceBundle: {
        published: Boolean(bundleRaw.published),
        artifact: String(bundleRaw.artifact ?? ''),
        sha256: String(bundleRaw.sha256 ?? ''),
        schemaVersion: String(bundleRaw.schema_version ?? ''),
        modelVersion: String(bundleRaw.model_version ?? ''),
      },
    },
    thumbnailCount,
    rubricWeights,
    corpusDisagreements,
    target: {
      formula: targetFormula,
      publicMetric,
      minimumPriorUploads,
      maximumPriorUploads,
      minimumAgeDays,
      minimumDurationSeconds,
      underperformBelowRatio,
      outperformAboveRatio,
      folds,
    },
    model: {
      version: String(bundleRaw.model_version ?? releaseRaw.schema_version),
      estimator: String(selectedRaw.estimator ?? ''),
      selectedModel,
      featureCount: selectedAblation.features,
      featureFamilies,
      minimumFeatureCoverage,
      minimumHistoryCoverage,
      priorOutcomeWindow: Number(modelSettings.prior_outcome_window),
      relativeThumbnailWindow: Number(modelSettings.relative_thumbnail_window),
      history: {
        kind: String(historySettings.kind ?? ''),
        alpha: Number(historySettings.alpha),
        weight: Number(historySettings.weight),
      },
      adaptive: {
        kind: String(adaptiveSettings.kind ?? ''),
        objective: String(adaptiveSettings.objective ?? ''),
        estimators: Number(adaptiveSettings.n_estimators),
        learningRate: Number(adaptiveSettings.learning_rate),
        maxDepth: Number(adaptiveSettings.max_depth),
        leaves: Number(adaptiveSettings.num_leaves),
        minimumChildSamples: Number(adaptiveSettings.min_child_samples),
        l1: Number(adaptiveSettings.reg_alpha),
        l2: Number(adaptiveSettings.reg_lambda),
        columnSample: Number(adaptiveSettings.colsample_bytree),
        weight: Number(adaptiveSettings.weight),
      },
    },
    modelAblations,
    controls,
    gates: {
      minimumMaeImprovement,
      minimumPairwiseAccuracy,
      minimumPairwiseImprovement,
      maximumEce,
    },
    v3StructuralArms: (structuralRaw.arms ?? []).map((arm: Record<string, any>) => ({
      name: String(arm.name),
      features: Number(arm.n_features),
      macroChannelAuc: Number(arm.macro_channel_auc),
    })),
    v3StructuralDelta: {
      observed: Number(structuralRaw.pre_registered_rule.observed_delta),
      ci95: structuralRaw.pre_registered_rule.ci95,
      passed: Boolean(structuralRaw.pre_registered_rule.met),
    },
    replication: {
      focalFeatures: focalFeatureNames.map(featureSignal),
      faceCountAuc: featureSignal('face_count').univariateMacroAuc,
      textAreaAuc: featureSignal('textd_area_frac').univariateMacroAuc,
      textHeightAuc: featureSignal('textd_max_height_frac').univariateMacroAuc,
      templateVariation: variationSegment
        ? {
            lowAuc: Number(variationSegment.bands.low.mean_auc),
            middleAuc: Number(variationSegment.bands.mid.mean_auc),
            highAuc: Number(variationSegment.bands.high.mean_auc),
            difference: Number(variationSegment.high_minus_low),
            ci95: variationSegment.gap_ci95,
          }
        : null,
    },
  };
}
