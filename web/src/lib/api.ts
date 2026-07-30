/** Typed client for the same-origin proxy (spec 19.2). */

export interface ProfileThumbnail {
  id: string;
  url: string;
  /** Observed age-adjusted percentile within this channel — measured, not predicted. */
  score: number;
  title: string;
  youtubeUrl: string;
  views?: number | null;
  published_at?: string | null;
}

/** One row of the descriptive top-vs-bottom comparison (spec 17.6). */
export interface LiftRow {
  feature: string;
  top_median: number;
  bottom_median: number;
  difference: number;
  ci95: [number, number];
  /** False when the bootstrap interval spans zero — no reliable distinction. */
  separates: boolean;
  n_top: number;
  n_bottom: number;
}

/** Which product branch the backend is serving (spec 1.4). */
export interface ReleaseState {
  model_loaded: boolean;
  model_version: string;
  release_status: string;
  candidate_scoring_enabled: boolean;
  pairwise_compare_enabled: boolean;
  /** Retained by v1 during migration; v4 never permits a failed-gate override. */
  gate_override?: boolean;
  override_notice?: string | null;
  /** Whether the gates passed on their own merits, ignoring any override. */
  gates_actually_passed?: boolean;
  macro_channel_auc?: number;
  macro_channel_auc_ci95?: [number, number];
  trained_at?: string;
}

/** One measurement pushing a candidate up or down, with its size. */
export interface Factor {
  feature: string;
  label: string;
  value: number;
  display_value: string;
  impact: number;
  detail: string;
  channel_top_median?: number | null;
  channel_bottom_median?: number | null;
}

/** A measurement on which one option beats the other. */
export interface Advantage {
  feature: string;
  label: string;
  a_value: string;
  b_value: string;
  impact: number;
  detail: string;
}

export interface ProfileResponse {
  channel_id: string;
  channel_title?: string | null;
  subscriber_count?: number | null;
  profile_version: string;
  baseline_thumbnails: ProfileThumbnail[];
  score_basis: string;
  eligible_videos: number;
  scanned_videos: number;
  window?: { from: string; to: string; eligible_videos: number } | null;
  dispersion?: number | null;
  lift_table: LiftRow[];
  release: ReleaseState;
}

export interface ScorePosition {
  below: number;
  ruler_size: number;
  percentile_interval: [number, number];
  text: string;
}

export interface ScoreResponse {
  /** "predictive" only when the G6 release gate passed; otherwise "diagnostic". */
  mode: 'predictive' | 'diagnostic';
  /** Null whenever the service declines to place the candidate. */
  position: ScorePosition | null;
  confidence: 'low' | 'moderate' | 'high' | 'none';
  observations: string[];
  strengths: Factor[];
  weaknesses: Factor[];
  /** "model_contribution" or "channel_history" — what the factors are based on. */
  factor_basis: string;
  detected: Record<string, number>;
  abstain: boolean;
  abstain_reason: string | null;
  gate_override: boolean;
  override_notice: string | null;
  model_version: string;
  profile_version: string;
  window: { from: string; to: string; eligible_videos: number };
  caveat: string;
}

export interface CompareDifference {
  feature: string;
  label: string;
  a: number;
  b: number;
  difference: number;
}

export interface CompareResponse {
  verdict: 'a' | 'b' | 'too_close';
  pairwise_preference_probability: number | null;
  threshold: number;
  abstain: boolean;
  abstain_reason: string | null;
  detected_a: Record<string, number>;
  detected_b: Record<string, number>;
  differences: CompareDifference[];
  a_advantages: Advantage[];
  b_advantages: Advantage[];
  gate_override: boolean;
  override_notice: string | null;
  model_version: string;
  caveat: string;
}

export interface JobResponse {
  job_id: string;
  state: 'queued' | 'running' | 'succeeded' | 'failed' | 'expired_on_restart';
  step: string;
  completed: number;
  total: number;
  queue_position: number;
  result_url: string | null;
}

export type RubricBand = 'strong' | 'mixed' | 'needs_attention' | null;
export type CorpusAgreement = 'agreed' | 'disagreed' | 'mixed' | 'not_tested';

export interface RubricInput {
  key: string;
  raw_value: number | null;
  signed_percentile: number | null;
  research_direction: 'higher' | 'lower';
  available: boolean;
  reason: string | null;
  credit_source: string;
  corpus_agreement: CorpusAgreement;
}

export interface RubricCriterion {
  key: string;
  label: string;
  declared_weight: number;
  formula: string;
  evidence_type: string;
  sources: string[];
  score: number | null;
  coverage: number;
  band: RubricBand;
  band_reference: string;
  corpus_direction: CorpusAgreement;
  measured_inputs: RubricInput[];
}

export interface RubricResult {
  version: string;
  label: string;
  score: number | null;
  score_coverage: number;
  minimum_score_coverage: number;
  available: boolean;
  withheld_reason: string | null;
  band: RubricBand;
  band_reference: string;
  criteria: RubricCriterion[];
  available_dimensions: string[];
  reference: Record<string, unknown>;
  recognition?: {
    available: boolean;
    engine: string;
    text: string | null;
    word_count: number | null;
    reason: string | null;
  };
  semantic_model?: {
    available: boolean;
    model_id: string;
    revision: string;
    reason: string | null;
  };
}

export interface NormalizedBox {
  x: number;
  y: number;
  width: number;
  height: number;
  confidence?: number;
}

export interface OverlayGeometry {
  coordinate_space: 'normalized_0_1';
  text_boxes: NormalizedBox[];
  face_boxes: NormalizedBox[];
  focal_region: NormalizedBox | null;
  safe_zone: NormalizedBox;
  duration_badge: NormalizedBox;
  saliency_grid: {
    columns: number;
    rows: number;
    values: number[][];
  };
  availability: {
    text_boxes: { available: boolean; reason: string | null };
    face_boxes: { available: boolean; reason: string | null };
  };
}

export interface ChannelContext {
  available: boolean;
  channel: string;
  niche: string;
  reference_uploads: number;
  percentiles: Record<string, number>;
  reason: string | null;
}

export interface GatedPredictionUnavailable {
  available: false;
  output: 'relative_lift' | 'classification_probability' | 'performance_ranking';
  reason: string;
  release_artifact: string;
}

export interface GatedPredictionAvailable {
  available: true;
  output: 'relative_lift' | 'classification_probability' | 'performance_ranking';
  release_artifact: string;
  model_version: string;
  feature_coverage?: number;
  prediction_horizon_days?: number;
  relative_lift?: number;
  predicted_class?: 'underperform' | 'neutral' | 'outperform';
  probabilities?: {
    underperform: number;
    neutral: number;
    outperform: number;
  };
  ordering?: Array<{
    candidate: number;
    predicted_residual: number;
    rank: number;
  }>;
}

export type GatedPrediction = GatedPredictionUnavailable | GatedPredictionAvailable;

export interface V2AnalysisResponse {
  version: string;
  rubric: RubricResult;
  channel_context: ChannelContext;
  performance_prediction: GatedPrediction;
  overlays: OverlayGeometry;
  observations: string[];
  evidence: Record<string, unknown>;
}

export interface V2ProfileUpload {
  video_id: string;
  title: string;
  published_at: string | null;
  duration_seconds: number | null;
  views: number | null;
  thumbnail_url: string;
  youtube_url: string;
  grade_status: string;
  observed_relative_performance: {
    expected_baseline_views: number;
    ratio: number;
    relative_lift: number;
    class: 'underperform' | 'neutral' | 'outperform';
    target_y: number;
  } | null;
  rubric: RubricResult | null;
  channel_percentiles: Record<string, number>;
  performance_prediction: GatedPrediction;
}

export interface V2ProfileResponse {
  version: string;
  channel: {
    channel_id?: string;
    title?: string;
    subscriber_count?: number | null;
    [key: string]: unknown;
  };
  niche: string;
  uploads: V2ProfileUpload[];
  counts: {
    scanned: number;
    long_form: number;
    returned: number;
    rubric_measured: number;
  };
  rubric: {
    label: string;
    criterion_score_references: Record<string, number[]>;
  };
  channel_context: {
    available: boolean;
    reference_uploads: number;
    percentile_basis: string;
  };
  performance_prediction: GatedPrediction;
}

export interface CriterionDifferenceRow {
  criterion: string;
  label: string;
  scores: Array<number | null>;
  spread: number | null;
}

export interface V2RankingCandidate {
  candidate: number;
  rubric: RubricResult;
  channel_context: ChannelContext;
  overlays: OverlayGeometry;
  observations: string[];
}

export interface V2RankingResponse {
  version: string;
  shared_context: {
    title: string;
    channel: string;
    niche: string;
  };
  candidates: V2RankingCandidate[];
  rubric_ranking: {
    available: boolean;
    reason: string | null;
    ordering: Array<{ candidate: number; score: number; rank: number }>;
  };
  criterion_difference_heatmap: CriterionDifferenceRow[];
  performance_prediction: GatedPrediction;
  evidence: Record<string, unknown>;
}

export type V3FrameworkBand =
  | 'strong'
  | 'mixed'
  | 'needs_attention'
  | 'unavailable';

export interface V3ReferenceMarkers {
  label: string;
  rows: number;
  q1: number | null;
  median: number | null;
  q3: number | null;
  percentile: number | null;
}

export interface V3FrameworkCriterion
  extends Omit<RubricCriterion, 'band' | 'band_reference'> {
  band: Exclude<V3FrameworkBand, 'unavailable'> | null;
  band_reference: string;
  status: string;
  reference: V3ReferenceMarkers;
  visual_evidence: string[];
  text_description: string;
}

export interface V3Framework {
  version: string;
  source_rubric_version: string;
  score: number | null;
  coverage: number;
  minimum_coverage: number;
  band: V3FrameworkBand;
  available: boolean;
  withheld_reason: string | null;
  reference: {
    type: 'recent_channel' | 'category';
    label: string;
    rows: number;
    channels: number;
    category: string;
  };
  criteria: V3FrameworkCriterion[];
  unusual_candidate: boolean;
  recognition: RubricResult['recognition'] | null;
  semantic_model: RubricResult['semantic_model'] | null;
}

export interface V3CategoryContext {
  requested_category: string;
  requested_label: string;
  reference_category: string;
  reference_label: string;
  fallback_used: boolean;
  fallback_reason: string | null;
  percentile: number | null;
  reference_rows: number;
  reference_channels: number;
}

export interface V3PerformancePrediction {
  available: boolean;
  mode: 'cold_start' | 'personalized' | 'unavailable';
  headline: string;
  reason: string | null;
  relative_lift: {
    point: number;
    interval: [number, number];
    confidence: number;
  } | null;
  class_probabilities: {
    below_usual: number;
    near_usual: number;
    above_usual: number;
  } | null;
  predicted_class?: 'below_usual' | 'near_usual' | 'above_usual';
  feature_coverage?: number;
  earlier_uploads_used: number;
  model_version: string | null;
  release_artifact: string;
  release_gate_passed: boolean;
  caveat: string;
}

export interface V3Recommendation {
  criterion: string;
  title: string;
  direction: string;
  evidence_target: string;
  visual_evidence: string[];
}

export interface V3OverlayGeometry extends OverlayGeometry {
  criterion_map: Record<string, string[]>;
}

export interface V3AnalysisResponse {
  version: string;
  summary: {
    state: V3FrameworkBand;
    headline: string;
    explanation: string;
    limitation: string;
  };
  framework: V3Framework;
  category_context: V3CategoryContext;
  performance_prediction: V3PerformancePrediction;
  recommendations: V3Recommendation[];
  overlays: V3OverlayGeometry;
  evidence: {
    framework_version: string;
    category_reference_version: string;
    model_version: string | null;
    reference_rows: number;
    reference_channels: number;
    measurement_coverage: number;
    fallback_reason: string | null;
    release_gate_state: Record<string, unknown>;
    artifact_ids: Record<
      string,
      {
        path: string;
        sha256: string;
      }
    >;
    image_retention_policy: string;
    image_retained: boolean;
    public_views_are_associational: boolean;
  };
}

export type V5FrameworkBand = V3FrameworkBand;
export type V5ReferenceMarkers = V3ReferenceMarkers;
export type V5FrameworkCriterion = V3FrameworkCriterion;

export interface V5Framework
  extends Omit<V3Framework, 'reference' | 'criteria'> {
  reference: {
    type: 'category';
    label: string;
    rows: number;
    channels: number;
    category: string;
  };
  criteria: V5FrameworkCriterion[];
}

export type V5CategoryContext = V3CategoryContext;
export type V5Recommendation = V3Recommendation;
export type V5OverlayGeometry = V3OverlayGeometry;

export interface V5ExperimentalCategorySuggestion {
  category_id: string;
  label: string;
  probability: number;
}

export interface V5Interval {
  low: number;
  high: number;
  resamples?: number;
  channels?: number;
}

export interface V5ExperimentalClassification {
  suggestions: V5ExperimentalCategorySuggestion[];
  macro_f1: number;
  balanced_accuracy: number;
  calibration_temperature?: number | null;
  expected_calibration_error?: number | null;
  interval?: V5Interval | null;
  caveat: string;
}

export interface V5ExperimentalRegression {
  estimate_log_ratio: number;
  direction:
    | 'above_baseline_signal'
    | 'near_baseline_signal'
    | 'below_baseline_signal';
  decision_grade: boolean;
  validation: {
    r2: number;
    mae: number;
    spearman: number;
    pairwise_accuracy: number;
    interval?: V5Interval | null;
  };
  caveat: string;
}

export interface V5ExperimentalModel {
  available: boolean;
  status: string;
  version: string;
  reason: string | null;
  classification: V5ExperimentalClassification | null;
  category_fit?: V5CategoryFit | null;
  convention_gap?: V5ConventionGap | null;
  regression: V5ExperimentalRegression | null;
  feature_coverage?: number;
  missing_features: string[];
  decision_role: 'research_only';
  rubric_affected: false;
  artifacts: Record<
    string,
    {
      path: string;
      sha256: string;
    }
  >;
}

export type V5Typicality = 'typical' | 'unusual' | 'unknown';

export interface V5Counts {
  per_hundred_more_typical: number;
  per_hundred_less_typical: number;
  percentile: number;
}

export interface V5TypicalityPanel {
  label: string;
  counts: V5Counts | null;
  state: V5Typicality;
  reference_rows: number | null;
  reference_channels: number | null;
  fallback_used: boolean;
  sentence: string | null;
}

export interface V5ConventionGapRow {
  measurement: string;
  label: string;
  direction: 'more' | 'less';
  direction_word: string;
  sentence: string;
  measured: number;
  expected: number;
  z: number;
  held_out_r2: number;
}

export interface V5ConventionGap {
  available: boolean;
  reason: string | null;
  rows?: V5ConventionGapRow[];
  considered?: number;
  reportable?: number;
  image_embedding_used?: boolean;
  validation?: {
    best_r2: number | null;
    median_r2: number | null;
    targets: number | null;
    interval?: { low: number; high: number; channels: number } | null;
  };
}

export interface V5CategoryFit {
  available: boolean;
  reason: string | null;
  category?: string;
  label?: string;
  fit_mass?: number;
  counts?: V5Counts & {
    reference_rows: number;
    reference_channels: number;
    median: number | null;
  } | null;
  sentence?: string | null;
  state?: V5Typicality;
  typical_official_categories?: {
    category_id: string;
    label: string;
    share: number;
  }[];
}

export interface V5ChannelThumbnail {
  video_id: string;
  title: string;
  thumbnail_url: string;
  published_at: string;
  measured: boolean;
}

export interface V5ChannelContext {
  available: boolean;
  reason: string | null;
  label: string;
  counts: V5Counts | null;
  state: V5Typicality;
  sentence: string | null;
  compared_uploads?: number;
  thumbnails: V5ChannelThumbnail[];
  scoring_affected: false;
  limitation?: string;
}

export interface V5Report {
  verdict: {
    headline: string;
    category_state: V5Typicality;
    channel_state: V5Typicality;
    limitation: string;
  };
  category_typicality: V5TypicalityPanel;
  channel_typicality: {
    label: string;
    counts: V5Counts | null;
    state: V5Typicality;
    sentence: string | null;
    thumbnails?: { video_id: string; thumbnail_url: string; title: string }[];
  } | null;
  convention_gap: V5ConventionGap | null;
  category_fit: V5CategoryFit | null;
  checks: V5FrameworkCriterion[];
  observations: V5Recommendation[];
}

export interface V5AnalysisResponse {
  version: string;
  report: V5Report;
  technical: Record<string, unknown>;
  summary: {
    state: V5FrameworkBand;
    headline: string;
    explanation: string;
    limitation: string;
  };
  framework: V5Framework;
  category_context: V5CategoryContext;
  experimental_model: V5ExperimentalModel | null;
  recommendations: V5Recommendation[];
  overlays: V5OverlayGeometry;
  evidence: {
    framework_version: string;
    rubric_version: string;
    category_reference_version: string;
    reference_rows: number;
    reference_channels: number;
    measurement_coverage: number;
    fallback_reason: string | null;
    execution: {
      product_question: string;
      required_inputs: string[];
      feature_extraction: string;
      decision_layer: string;
      rubric_weights: string;
      category_calibration: string;
      category_weights_learned: boolean;
      supervised_regression_used: boolean;
      supervised_classification_used: boolean;
      performance_targets_used: boolean;
      performance_prediction_available: boolean;
    };
    weight_policy: {
      mode: string;
      learned_from_performance: boolean;
      adjusted_by_category: boolean;
      note: string;
    };
    artifact_ids: Record<
      string,
      {
        path: string;
        sha256: string;
      }
    >;
    image_retention_policy: string;
    image_retained: boolean;
    performance_labels_used: boolean;
  };
}

export interface AttentionDriver {
  feature: string;
  label: string;
  effect: number;
  direction: 'supports' | 'limits';
  sentence: string;
}

export interface AttentionDeviceScore {
  device: 'mobile' | 'desktop';
  score: number;
  interval: [number, number];
  band: 'stronger_signal' | 'middle' | 'weaker_signal';
  confidence: 'low' | 'very_low';
  summary: string;
  rank_statement: string;
  drivers: AttentionDriver[];
  recommendation: string;
  completed_sessions: number;
  choice_trials: number;
  validation: {
    folds: number;
    split_unit: string;
    image_probability_lift: number;
    image_top1_lift: number;
    image_log_loss_change: number;
    baseline: Record<string, number>;
    full_model: Record<string, number>;
  };
}

export interface AttentionScoreResponse {
  available: true;
  status: 'research_preview';
  model_version: string;
  study: {
    study_version: string;
    completed_participants: number;
    completed_sessions: number;
    choice_trials: number;
    stimuli: number;
    selected_by_category: Record<string, number>;
    question: string;
    target: string;
  };
  reference: {
    category: string;
    label: string;
    thumbnails: number;
  };
  mobile: AttentionDeviceScore;
  desktop: AttentionDeviceScore;
  limitation: string;
  title_used: false;
  position_controlled_during_training: true;
  quality_score_affected: false;
  performance_labels_used: false;
}

export interface AttentionPairDevice {
  device: 'mobile' | 'desktop';
  verdict: 'a' | 'b' | 'too_close';
  headline: string;
  score_a: number;
  score_b: number;
  score_gap: number;
  bootstrap_lean_to_a: number;
  confidence: 'low' | 'very_low';
  reasons: string[];
  recommendation: string;
}

export interface AttentionCompareResponse {
  available: true;
  status: 'research_preview';
  model_version: string;
  mobile: AttentionPairDevice;
  desktop: AttentionPairDevice;
  limitation: string;
  title_used: false;
  position_controlled_during_training: true;
  quality_score_affected: false;
  performance_labels_used: false;
}

async function proxyFetch(path: string, init?: RequestInit): Promise<Response> {
  return fetch(`/api/proxy?path=${encodeURIComponent(path)}`, init);
}

export async function createProfileJob(channel: string): Promise<{ job_id: string }> {
  const res = await proxyFetch('/v1/profiles', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ channel, force_refresh: false }),
  });
  if (!res.ok) throw new Error(`Profile request failed (${res.status})`);
  return res.json();
}

export async function getJob(jobId: string): Promise<JobResponse> {
  const res = await proxyFetch(`/v1/jobs/${jobId}`);
  if (!res.ok) throw new Error(`Job poll failed (${res.status})`);
  return res.json();
}

export async function getProfile(channelId: string): Promise<ProfileResponse> {
  // Channel handles/IDs are path-safe ([A-Za-z0-9_@.-]); the backend verifies
  // the HMAC against the decoded path, so percent-encoding here breaks the signature.
  const res = await proxyFetch(`/v1/profiles/${channelId}`);
  if (!res.ok) throw new Error(await errorMessage(res, 'Profile fetch failed'));
  return res.json();
}

/** Server release state, used to decide which branch the UI should render. */
export async function getReleaseState(): Promise<ReleaseState> {
  const res = await proxyFetch('/v1/version');
  if (!res.ok) throw new Error(`Version fetch failed (${res.status})`);
  return res.json();
}

export async function scoreCandidate(input: {
  image: File;
  title: string;
  channelId: string;
  profileVersion: string;
}): Promise<ScoreResponse> {
  const formData = new FormData();
  formData.append('image', input.image);
  formData.append('title', input.title);
  formData.append('channel_id', input.channelId);
  formData.append('profile_version', input.profileVersion);
  const res = await proxyFetch('/v1/scores', { method: 'POST', body: formData });
  if (!res.ok) throw new Error(await errorMessage(res, 'Scoring failed'));
  return res.json();
}

export async function compareCandidates(input: {
  imageA: File;
  titleA: string;
  imageB: File;
  titleB: string;
  channelId: string;
  profileVersion: string;
}): Promise<CompareResponse> {
  const formData = new FormData();
  formData.append('image_a', input.imageA);
  formData.append('title_a', input.titleA);
  formData.append('image_b', input.imageB);
  formData.append('title_b', input.titleB);
  formData.append('channel_id', input.channelId);
  formData.append('profile_version', input.profileVersion);
  const res = await proxyFetch('/v1/comparisons', { method: 'POST', body: formData });
  if (!res.ok) throw new Error(await errorMessage(res, 'Comparison failed'));
  return res.json();
}

const inFlightProfiles = new Map<string, Promise<V2ProfileResponse>>();

function profileRequestKey(channel: string): string {
  const normalized = channel.trim().toLowerCase();
  if (normalized.startsWith('uc') && normalized.length === 24) return normalized;
  return normalized.startsWith('@') ? normalized : `@${normalized}`;
}

export function getProfileV2(channel: string): Promise<V2ProfileResponse> {
  const key = profileRequestKey(channel);
  const existing = inFlightProfiles.get(key);
  if (existing) return existing;

  const request = proxyFetch(`/v2/profiles/${channel}`)
    .then(async (res) => {
      if (!res.ok) throw new Error(await errorMessage(res, 'Channel analysis failed'));
      return res.json() as Promise<V2ProfileResponse>;
    })
    .finally(() => {
      if (inFlightProfiles.get(key) === request) {
        inFlightProfiles.delete(key);
      }
    });
  inFlightProfiles.set(key, request);
  return request;
}

export async function analyseThumbnailV2(input: {
  image: File;
  title: string;
  channel: string;
  niche?: string;
}): Promise<V2AnalysisResponse> {
  const formData = new FormData();
  formData.append('image', input.image);
  formData.append('title', input.title);
  formData.append('channel', input.channel);
  if (input.niche?.trim()) formData.append('niche', input.niche.trim());
  const res = await proxyFetch('/v2/analyses', { method: 'POST', body: formData });
  if (!res.ok) throw new Error(await errorMessage(res, 'Thumbnail analysis failed'));
  return res.json();
}

export async function analyseThumbnailV3(input: {
  image: File;
  title: string;
  category: string;
  channel?: string;
}): Promise<V3AnalysisResponse> {
  const formData = new FormData();
  formData.append('image', input.image);
  formData.append('title', input.title);
  formData.append('category', input.category);
  if (input.channel?.trim()) formData.append('channel', input.channel.trim());
  const res = await proxyFetch('/v3/analyses', { method: 'POST', body: formData });
  if (!res.ok) throw new Error(await errorMessage(res, 'Thumbnail review failed'));
  return res.json();
}

export async function analyseThumbnailV5(input: {
  image: File;
  title: string;
  category: string;
}): Promise<V5AnalysisResponse> {
  const formData = new FormData();
  formData.append('image', input.image);
  formData.append('title', input.title);
  formData.append('category', input.category);
  const res = await proxyFetch('/v5/analyses', { method: 'POST', body: formData });
  if (!res.ok) throw new Error(await errorMessage(res, 'Thumbnail review failed'));
  return res.json();
}

export async function scoreAttention(input: {
  image: File;
  category: string;
}): Promise<AttentionScoreResponse> {
  const formData = new FormData();
  formData.append('image', input.image);
  formData.append('category', input.category);
  const res = await proxyFetch('/v1/attention/score', {
    method: 'POST',
    body: formData,
  });
  if (!res.ok) throw new Error(await errorMessage(res, 'Attention test failed'));
  return res.json();
}

export async function compareAttention(input: {
  imageA: File;
  imageB: File;
  category: string;
}): Promise<AttentionCompareResponse> {
  const formData = new FormData();
  formData.append('image_a', input.imageA);
  formData.append('image_b', input.imageB);
  formData.append('category', input.category);
  const res = await proxyFetch('/v1/attention/compare', {
    method: 'POST',
    body: formData,
  });
  if (!res.ok) throw new Error(await errorMessage(res, 'Attention comparison failed'));
  return res.json();
}

/**
 * Optional self-comparison. A separate request on purpose: the fixed review
 * must stay reproducible from image, title and category alone.
 */
export async function channelContextV5(input: {
  image: File;
  title: string;
  category: string;
  channel: string;
}): Promise<V5ChannelContext> {
  const formData = new FormData();
  formData.append('image', input.image);
  formData.append('title', input.title);
  formData.append('category', input.category);
  formData.append('channel', input.channel);
  const res = await proxyFetch('/v5/channel-context', {
    method: 'POST',
    body: formData,
  });
  if (!res.ok) throw new Error(await errorMessage(res, 'Channel comparison failed'));
  return res.json();
}

export async function rankThumbnailsV2(input: {
  images: File[];
  title: string;
  channel: string;
  niche?: string;
}): Promise<V2RankingResponse> {
  if (input.images.length !== 2 && input.images.length !== 3) {
    throw new Error('Choose exactly two or three candidates.');
  }
  const formData = new FormData();
  input.images.forEach((image) => formData.append('images', image));
  formData.append('title', input.title);
  formData.append('channel', input.channel);
  if (input.niche?.trim()) formData.append('niche', input.niche.trim());
  const res = await proxyFetch('/v2/rankings', { method: 'POST', body: formData });
  if (!res.ok) throw new Error(await errorMessage(res, 'Candidate ranking failed'));
  return res.json();
}

/**
 * Resolve a YouTube link (video URL, video ID, or i.ytimg.com image URL)
 * into a File via the allowlisted same-origin thumbnail fetcher.
 */
export async function fetchThumbnailFromLink(link: string): Promise<File> {
  const res = await fetch(`/api/thumbnail?src=${encodeURIComponent(link)}`);
  if (!res.ok) {
    const data = await res.json().catch(() => null);
    throw new Error(data?.error ?? 'Could not fetch a thumbnail from that link.');
  }
  const blob = await res.blob();
  return new File([blob], 'thumbnail-from-link.jpg', { type: blob.type || 'image/jpeg' });
}

/** Unwrap the API's typed error envelope so users see the real reason. */
async function errorMessage(res: Response, fallback: string): Promise<string> {
  try {
    const data = await res.json();
    if (data?.error?.message) return data.error.message;
  } catch {
    /* fall through to the generic message */
  }
  return `${fallback} (${res.status})`;
}
