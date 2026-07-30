import type {
  AttentionCompareResponse,
  AttentionScoreResponse,
  GatedPrediction,
  OverlayGeometry,
  RubricCriterion,
  RubricResult,
  V2AnalysisResponse,
  V2ProfileResponse,
  V2RankingResponse,
  V5AnalysisResponse,
  V5ChannelContext,
  V5FrameworkBand,
} from '../../src/lib/api';

const CRITERIA = [
  ['small_screen_readability', 'Small-screen readability'],
  ['visual_hierarchy', 'Visual hierarchy'],
  ['subject_separation', 'Subject separation'],
  ['controlled_clutter', 'Controlled clutter'],
  ['title_thumbnail_complementarity', 'Title-thumbnail complementarity'],
  ['emotional_visual_hook', 'Emotional or visual hook'],
  ['channel_niche_fit', 'Channel or niche fit'],
] as const;

export const ONE_PIXEL_PNG = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=',
  'base64',
);

export function attentionScoreFixture(): AttentionScoreResponse {
  const device = (
    name: 'mobile' | 'desktop',
    score: number,
  ): AttentionScoreResponse['mobile'] => ({
    device: name,
    score,
    interval: [score - 9, score + 8],
    band: 'stronger_signal',
    confidence: 'low',
    summary: 'This image contains more of the visual patterns selected first.',
    rank_statement: `It sits above about ${Math.round(score)} in 100 Education thumbnails on this ${name} signal.`,
    drivers: [
      {
        feature: 'saliency',
        label: 'clear focal point',
        effect: 0.2,
        direction: 'supports',
        sentence:
          'A clear focal point gives the eye one obvious place to land. Its current level raised this score when compared with the study thumbnails.',
      },
      {
        feature: 'clutter',
        label: 'visual busyness',
        effect: -0.1,
        direction: 'limits',
        sentence:
          'Visual busyness is the amount of detail competing in the image. Its current level lowered this score when compared with the study thumbnails.',
      },
    ],
    recommendation: 'Keep the focal point and reduce one competing detail.',
    completed_sessions: 33,
    choice_trials: 330,
    validation: {
      folds: 5,
      split_unit: 'respondent',
      image_probability_lift: 0.05,
      image_top1_lift: 0.04,
      image_log_loss_change: -0.02,
      baseline: {},
      full_model: {},
    },
  });

  return {
    available: true,
    status: 'research_preview',
    model_version: 'attention-test',
    study: {
      study_version: 'study-test',
      completed_participants: 33,
      completed_sessions: 33,
      choice_trials: 330,
      stimuli: 500,
      selected_by_category: { education: 50 },
      question: 'Which thumbnail catches your eye first?',
      target: 'first choice',
    },
    reference: {
      category: 'education',
      label: 'Education',
      thumbnails: 50,
    },
    mobile: device('mobile', 78),
    desktop: device('desktop', 72),
    limitation: 'This is an attention signal.',
    title_used: false,
    position_controlled_during_training: true,
    quality_score_affected: false,
    performance_labels_used: false,
  };
}

export function attentionCompareFixture(): AttentionCompareResponse {
  const device = (
    name: 'mobile' | 'desktop',
    scoreA: number,
    scoreB: number,
  ): AttentionCompareResponse['mobile'] => ({
    device: name,
    verdict: scoreA > scoreB ? 'a' : scoreB > scoreA ? 'b' : 'too_close',
    headline:
      scoreA > scoreB
        ? `Draft A has the clearer ${name} first-look signal.`
        : `Draft B has the clearer ${name} first-look signal.`,
    score_a: scoreA,
    score_b: scoreB,
    score_gap: Math.abs(scoreA - scoreB),
    bootstrap_lean_to_a: scoreA > scoreB ? 0.68 : 0.32,
    confidence: 'low',
    reasons: ['One draft gives the eye a clearer focal point.'],
    recommendation: 'Use the lean as one clue, then check whether the visual promise is honest.',
  });

  return {
    available: true,
    status: 'research_preview',
    model_version: 'attention-test',
    mobile: device('mobile', 74, 61),
    desktop: device('desktop', 69, 64),
    limitation: 'This is an attention signal.',
    title_used: false,
    position_controlled_during_training: true,
    quality_score_affected: false,
    performance_labels_used: false,
  };
}

export function channelContextFixture(): V5ChannelContext {
  return {
    available: true,
    reason: null,
    label: 'Test Kitchen',
    counts: {
      per_hundred_more_typical: 8,
      per_hundred_less_typical: 92,
      percentile: 92,
    },
    // Deliberately mirrors the stale API state that caused the original UI
    // contradiction. The report must use the directional position as truth.
    state: 'unusual',
    sentence:
      "It looks more like the channel's recent visual style than 11 of the last 12 uploads we measured.",
    compared_uploads: 12,
    thumbnails: [
      {
        video_id: 'recent-1',
        title: 'A recent upload',
        thumbnail_url: 'https://i.ytimg.com/vi/recent-1/hqdefault.jpg',
        published_at: '2026-07-20T00:00:00Z',
        measured: true,
      },
    ],
    scoring_affected: false,
  };
}

function criterion(
  [key, label]: (typeof CRITERIA)[number],
  index: number,
  offset = 0,
): RubricCriterion {
  const score = Math.min(96, 54 + index * 5 + offset);
  return {
    key,
    label,
    declared_weight: index === 0 || index === 4 ? 0.2 : index === 6 ? 0.05 : 0.15,
    formula: `equal_mean(${key})`,
    evidence_type: 'research-informed measurement',
    sources: ['config/v4/rubric.yaml'],
    score,
    coverage: 1,
    band: score >= 75 ? 'strong' : 'mixed',
    band_reference: 'channel_or_niche_quartiles',
    corpus_direction: index % 3 === 0 ? 'disagreed' : 'agreed',
    measured_inputs: [
      {
        key: `${key}_input`,
        raw_value: 0.5,
        signed_percentile: score,
        research_direction: 'higher',
        available: true,
        reason: null,
        credit_source: 'measured',
        corpus_agreement: index % 3 === 0 ? 'disagreed' : 'agreed',
      },
    ],
  };
}

export function rubric(offset = 0): RubricResult {
  return {
    version: '4.0.0',
    label: 'Provisional research-informed design score',
    score: 68 + offset,
    score_coverage: 1,
    minimum_score_coverage: 0.8,
    available: true,
    withheld_reason: null,
    band: 'mixed',
    band_reference: 'channel_or_niche_quartiles',
    criteria: CRITERIA.map((row, index) => criterion(row, index, offset)),
    available_dimensions: CRITERIA.map(([key]) => `${key}_input`),
    reference: { thumbnail_count: 42488 },
  };
}

export const overlays: OverlayGeometry = {
  coordinate_space: 'normalized_0_1',
  text_boxes: [{ x: 0.08, y: 0.1, width: 0.32, height: 0.18 }],
  face_boxes: [{ x: 0.62, y: 0.16, width: 0.2, height: 0.42 }],
  focal_region: { x: 0.55, y: 0.12, width: 0.32, height: 0.55 },
  safe_zone: { x: 0.04, y: 0.05, width: 0.92, height: 0.87 },
  duration_badge: { x: 0.78, y: 0.82, width: 0.22, height: 0.18 },
  saliency_grid: {
    columns: 3,
    rows: 2,
    values: [[0.1, 0.4, 0.9], [0.2, 0.6, 0.3]],
  },
  availability: {
    text_boxes: { available: true, reason: null },
    face_boxes: { available: true, reason: null },
  },
};

export const predictionOff: GatedPrediction = {
  available: false,
  output: 'relative_lift',
  reason: 'Both v4 evaluation regimes must pass.',
  release_artifact: 'artifacts/v4/release.json',
};

export const predictionOn: GatedPrediction = {
  available: true,
  output: 'classification_probability',
  release_artifact: 'artifacts/v4/release.json',
  model_version: '4.1.0-test',
  feature_coverage: 0.94,
  prediction_horizon_days: 14,
  relative_lift: 0.12,
  predicted_class: 'outperform',
  probabilities: {
    underperform: 0.12,
    neutral: 0.28,
    outperform: 0.6,
  },
};

function v5Headline(state: V5FrameworkBand): string {
  if (state === 'strong') return 'Strong framework alignment for Education';
  if (state === 'mixed') return 'Mixed framework alignment for Education';
  if (state === 'needs_attention') return 'Needs review for Education';
  return 'We could not complete the review';
}

export function v5AnalysisFixture({
  state = 'strong',
  fallback = false,
}: {
  state?: V5FrameworkBand;
  fallback?: boolean;
} = {}): V5AnalysisResponse {
  const sourceRubric = rubric();
  const criteria = sourceRubric.criteria.map((sourceRow, index) => ({
    ...(index === 6
      ? { ...sourceRow, key: 'category_fit', label: 'Category fit' }
      : sourceRow),
    band: index < 4 ? 'strong' as const : index < 6 ? 'mixed' as const : 'needs_attention' as const,
    band_reference: 'category',
    status: index < 4 ? 'Stronger Education range' : index < 6 ? 'Typical Education range' : 'Worth another look for Education',
    reference: {
      label: 'Education',
      rows: 9565,
      q1: 42,
      median: 54,
      q3: 68,
      percentile: Math.min(99, 62 + index * 4),
    },
    visual_evidence: index < 4 ? ['saliency', 'focal_region'] : ['recognized_text'],
    text_description: `${sourceRow.label}: ${sourceRow.score} out of 100 in the Education reference.`,
  }));
  const counts = {
    per_hundred_more_typical: 28,
    per_hundred_less_typical: 72,
    percentile: 72,
  };
  const recommendations = criteria.slice(-3).map((criterion, index) => ({
    criterion: criterion.key,
    title: ['Check title repetition', 'Make the visual event specific', 'Review category fit'][index],
    direction: [
      'Consider letting the image add a different piece of information.',
      'Confirm that the image communicates a specific reveal or contrast.',
      'Compare this draft with nearby category examples without copying them.',
    ][index],
    evidence_target: `criterion-${criterion.key}`,
    visual_evidence: criterion.visual_evidence,
  }));
  return {
    version: '5.0.0',
    report: {
      verdict: {
        headline:
          state === 'needs_attention'
            ? 'This stands apart from other Education thumbnails.'
            : 'This reads as a typical Education thumbnail.',
        category_state: state === 'needs_attention' ? 'unusual' : 'typical',
        channel_state: 'unknown',
        limitation:
          'Being usual or unusual is not the same as being good. We measure what is there; the creative call is yours.',
      },
      category_typicality: {
        label: 'Education',
        counts,
        state: state === 'needs_attention' ? 'unusual' : 'typical',
        reference_rows: 9565,
        reference_channels: 93,
        fallback_used: fallback,
        sentence:
          'About 28 in 100 Education thumbnails we measured sit closer to the middle than yours.',
      },
      channel_typicality: null,
      convention_gap: {
        available: true,
        reason: null,
        rows: [
          {
            measurement: 'textd_box_count',
            label: 'separate pieces of text',
            direction: 'more' as const,
            direction_word: 'more',
            sentence:
              'Titles like yours usually carry fewer separate pieces of text. Yours has more.',
            measured: 6,
            expected: 2.4,
            z: 2.1,
            held_out_r2: 0.171,
          },
        ],
        considered: 24,
        reportable: 1,
        image_embedding_used: false,
        validation: {
          best_r2: 0.1705,
          median_r2: 0.0443,
          targets: 24,
          interval: { low: 0.1183, high: 0.2151, channels: 390 },
        },
      },
      category_fit: {
        available: true,
        reason: null,
        category: 'education',
        label: 'Education',
        fit_mass: 0.41,
        counts: {
          ...counts,
          reference_rows: 6352,
          reference_channels: 88,
          median: 0.2635,
        },
        sentence:
          'About 28 in 100 Education thumbnails we measured read as more typically Education than yours.',
        state: 'typical' as const,
        typical_official_categories: [
          { category_id: '27', label: 'Education', share: 0.59 },
        ],
      },
      checks: criteria,
      observations: recommendations,
    },
    technical: {
      available: true,
      model_version: '5.1.0-experimental',
      interval_method:
        'Channel-clustered bootstrap. Rows within a channel are correlated, so the effective sample size is the channel count.',
      classification: {
        held_out_macro_f1: 0.5639,
        held_out_balanced_accuracy: 0.6113,
        macro_f1_interval_95: { low: 0.4932, high: 0.5976, channels: 390 },
        calibration_temperature: 1.8856,
        expected_calibration_error: 0.0496,
        category_fit_mass: 0.41,
        class_probabilities: [
          { category_id: '27', label: 'Education', probability: 0.42 },
        ],
      },
      convention_gap: {
        best_held_out_r2: 0.1705,
        median_held_out_r2: 0.0443,
        best_target_interval_95: { low: 0.1183, high: 0.2151, channels: 390 },
        image_embedding_used: false,
      },
      performance_regression: {
        held_out_r2: 0.003,
        interval_95: { low: -0.0019, high: 0.0077, channels: 390 },
        spearman: 0.0755,
        pairwise_accuracy: 0.5328,
        decision_grade: false,
        finding:
          'Reported as a negative result. The interval includes zero, so this target is not learnable from the thumbnail and title.',
      },
      rubric: {
        note: 'The seven-criterion score is a fixed weighted formula, not a learned model. Weights are configuration, not coefficients.',
        version: '5.0.0',
        score_coverage: 1,
      },
    },
    summary: {
      state,
      headline: v5Headline(state),
      explanation:
        state === 'unavailable'
          ? 'Some measurements were unavailable, so there is not enough evidence for a fair overall result.'
          : 'Based on the checks we could complete, this thumbnail aligns with the named research-informed framework.',
      limitation:
        state === 'mixed'
          ? 'A mixed result does not mean the video will underperform.'
          : state === 'needs_attention'
            ? 'A lower framework result does not mean the thumbnail cannot perform well.'
            : 'This is a design assessment, not a prediction of CTR or views.',
    },
    framework: {
      version: '5.0.0',
      source_rubric_version: '5.0.0',
      score: state === 'unavailable' ? null : 72,
      coverage: state === 'unavailable' ? 0.72 : 1,
      minimum_coverage: 0.8,
      band: state,
      available: state !== 'unavailable',
      withheld_reason:
        state === 'unavailable' ? 'Overall score requires 80% measurement coverage.' : null,
      reference: {
        type: 'category',
        label: fallback ? 'General or not sure' : 'Education',
        rows: fallback ? 42488 : 9565,
        channels: fallback ? 413 : 93,
        category: fallback ? 'general' : 'education',
      },
      criteria,
      unusual_candidate: false,
      recognition: {
        available: true,
        engine: 'test',
        text: 'VISIBLE WORDS',
        word_count: 2,
        reason: null,
      },
      semantic_model: {
        available: true,
        model_id: 'test/clip',
        revision: 'fixture',
        reason: null,
      },
    },
    category_context: {
      requested_category: fallback ? 'beauty_fashion' : 'education',
      requested_label: fallback ? 'Beauty and fashion' : 'Education',
      reference_category: fallback ? 'general' : 'education',
      reference_label: fallback ? 'General or not sure' : 'Education',
      fallback_used: fallback,
      fallback_reason: fallback
        ? 'The selected category does not yet meet the configured minimum row and channel counts, so the general thumbnail reference is used.'
        : null,
      percentile: state === 'unavailable' ? null : 81,
      reference_rows: fallback ? 42488 : 9565,
      reference_channels: fallback ? 413 : 93,
    },
    experimental_model: {
      available: true,
      status: 'available',
      version: '5.1.0-experimental',
      reason: null,
      classification: {
        suggestions: [
          { category_id: '27', label: 'Education', probability: 0.61 },
          {
            category_id: '28',
            label: 'Science & Technology',
            probability: 0.19,
          },
          { category_id: '22', label: 'People & Blogs', probability: 0.08 },
        ],
        macro_f1: 0.5638765395895465,
        balanced_accuracy: 0.6112839957600917,
        caveat:
          "This is a model suggestion, not a replacement for the creator's category choice.",
      },
      regression: {
        estimate_log_ratio: 0.04,
        direction: 'near_baseline_signal',
        decision_grade: false,
        validation: {
          r2: 0.0030282309685274456,
          mae: 0.8248284933023508,
          spearman: 0.07553514687727489,
          pairwise_accuracy: 0.5327738967519894,
        },
        caveat:
          'The held-out regression result is too weak for publishing or performance decisions.',
      },
      feature_coverage: 1,
      missing_features: [],
      decision_role: 'research_only',
      rubric_affected: false,
      artifacts: {
        model: {
          path: 'artifacts/v5/multitask-model.pt',
          sha256: 'c'.repeat(64),
        },
        preprocessor: {
          path: 'artifacts/v5/multitask-preprocessor.joblib',
          sha256: 'd'.repeat(64),
        },
        evaluation: {
          path: 'artifacts/v5/multitask-evaluation.json',
          sha256: 'e'.repeat(64),
        },
      },
    },
    recommendations,
    overlays: {
      ...overlays,
      criterion_map: {
        small_screen_readability: ['feed_size_preview', 'text_boxes'],
        visual_hierarchy: ['saliency', 'focal_region'],
      },
    },
    evidence: {
      framework_version: '5.0.0',
      rubric_version: '5.0.0',
      category_reference_version: '5.0.0',
      reference_rows: fallback ? 42488 : 9565,
      reference_channels: fallback ? 413 : 93,
      measurement_coverage: state === 'unavailable' ? 0.72 : 1,
      fallback_reason: fallback
        ? 'The selected category uses the general reference.'
        : null,
      execution: {
        product_question: 'How well does this align with the fixed framework?',
        required_inputs: ['image', 'title', 'category'],
        feature_extraction: 'pretrained_ml_and_computer_vision',
        decision_layer: 'deterministic_weighted_rubric',
        rubric_weights: 'fixed_and_versioned',
        category_calibration: 'label_free_reference_percentiles',
        category_weights_learned: false,
        supervised_regression_used: false,
        supervised_classification_used: false,
        performance_targets_used: false,
        performance_prediction_available: false,
      },
      weight_policy: {
        mode: 'fixed_versioned',
        learned_from_performance: false,
        adjusted_by_category: false,
        note: 'The category changes the comparison distribution only.',
      },
      artifact_ids: {
        framework_config: {
          path: 'config/v5/framework.yaml',
          sha256: 'a'.repeat(64),
        },
        category_reference: {
          path: 'artifacts/v5/category-reference.json',
          sha256: 'b'.repeat(64),
        },
      },
      image_retention_policy:
        'Uploaded thumbnail bytes are measured in memory and are not retained.',
      image_retained: false,
      performance_labels_used: false,
    },
  };
}

export function analysisFixture(
  prediction: GatedPrediction = predictionOff,
): V2AnalysisResponse {
  return {
    version: '4.0.0',
    rubric: rubric(),
    channel_context: {
      available: true,
      channel: '@test',
      niche: 'technology',
      reference_uploads: 32,
      percentiles: {
        sal_gini: 81,
        clutter_region_count: 21,
        legibility_ssim_120: 72,
      },
      reason: null,
    },
    performance_prediction: prediction,
    overlays,
    observations: [
      'Small-screen readability is mixed against this channel.',
      'Detected text overlaps the duration-badge region.',
      'Visual hierarchy differs from recent channel history.',
    ],
    evidence: { image_retained: false },
  };
}

export function rankingFixture(count: 2 | 3): V2RankingResponse {
  const rubrics = Array.from({ length: count }, (_, index) => rubric(index * 4));
  return {
    version: '4.0.0',
    shared_context: {
      title: 'One shared title',
      channel: '@test',
      niche: 'technology',
    },
    candidates: rubrics.map((candidateRubric, index) => ({
      candidate: index + 1,
      rubric: candidateRubric,
      channel_context: {
        available: true,
        channel: '@test',
        niche: 'technology',
        reference_uploads: 32,
        percentiles: { sal_gini: 40 + index * 10 },
        reason: null,
      },
      overlays,
      observations: [`Candidate ${index + 1} has a distinct hierarchy.`],
    })),
    rubric_ranking: {
      available: true,
      reason: null,
      ordering: rubrics
        .map((candidateRubric, index) => ({
          candidate: index + 1,
          score: candidateRubric.score ?? 0,
          rank: count - index,
        }))
        .reverse(),
    },
    criterion_difference_heatmap: CRITERIA.map(([key, label], criterionIndex) => {
      const scores = rubrics.map(
        (candidateRubric) => candidateRubric.criteria[criterionIndex].score,
      );
      return {
        criterion: key,
        label,
        scores,
        spread: Math.max(...scores.map(Number)) - Math.min(...scores.map(Number)),
      };
    }),
    performance_prediction: {
      ...predictionOff,
      output: 'performance_ranking',
    },
    evidence: { image_retained: false },
  };
}

export function profileFixture(): V2ProfileResponse {
  const uploads = [0.72, 1.0, 1.38].map((ratio, index) => ({
    video_id: `video-${index}`,
    title: `Measured upload ${index + 1}`,
    published_at: `2026-06-0${index + 1}T00:00:00+00:00`,
    duration_seconds: 600,
    views: 10_000 + index * 2_000,
    thumbnail_url: `https://i.ytimg.com/vi/video-${index}/mqdefault.jpg`,
    youtube_url: `https://www.youtube.com/watch?v=video-${index}`,
    grade_status: 'eligible',
    observed_relative_performance: {
      expected_baseline_views: 10_000,
      ratio,
      relative_lift: ratio - 1,
      class: ratio < 0.75 ? 'underperform' as const : ratio > 1.25 ? 'outperform' as const : 'neutral' as const,
      target_y: Math.log(ratio),
    },
    rubric: rubric(index * 3),
    channel_percentiles: { sal_gini: 30 + index * 20 },
    performance_prediction: predictionOff,
  }));
  return {
    version: '4.0.0',
    channel: { channel_id: 'test', title: 'Test Channel' },
    niche: 'technology',
    uploads,
    counts: { scanned: 45, long_form: 40, returned: 3, rubric_measured: 3 },
    rubric: {
      label: 'Provisional research-informed design score',
      criterion_score_references: {},
    },
    channel_context: {
      available: true,
      reference_uploads: 3,
      percentile_basis: 'latest measured long-form uploads',
    },
    performance_prediction: predictionOff,
  };
}
