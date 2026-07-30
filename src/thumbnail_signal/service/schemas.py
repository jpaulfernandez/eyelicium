"""Pydantic schemas for the FastAPI service per v3.2 specification."""

from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field


class ProfileRequest(BaseModel):
    channel: str
    force_refresh: bool = False


class ProfileAcceptedResponse(BaseModel):
    job_id: str
    state: str
    queue_position: int
    profile_cache_key: str


class ErrorDetail(BaseModel):
    code: str
    message: str
    request_id: str
    retryable: bool


class ErrorResponse(BaseModel):
    error: ErrorDetail


class JobResponse(BaseModel):
    job_id: str
    state: str
    step: str
    completed: int
    total: int
    queue_position: int
    result_url: str | None = None
    error: ErrorDetail | None = None


class ProfileThumbnail(BaseModel):
    id: str
    url: str
    score: float
    title: str
    youtubeUrl: str
    views: int | None = None
    published_at: str | None = None


class LiftRow(BaseModel):
    feature: str
    top_median: float
    bottom_median: float
    difference: float
    ci95: tuple[float, float]
    separates: bool
    n_top: int
    n_bottom: int


class ProfileResponse(BaseModel):
    channel_id: str
    channel_title: str | None = None
    subscriber_count: int | None = None
    profile_version: str
    baseline_thumbnails: list[ProfileThumbnail]
    # Distinguishes measured channel history from model output. The diagnostic
    # branch ships observed percentiles, never predictions.
    score_basis: str = "observed_age_adjusted_percentile"
    eligible_videos: int = 0
    scanned_videos: int = 0
    window: Optional["ScoreWindow"] = None
    dispersion: float | None = None
    lift_table: list[LiftRow] = Field(default_factory=list)
    release: dict[str, Any] = Field(default_factory=dict)


class Position(BaseModel):
    below: int
    ruler_size: int
    percentile_interval: tuple[int, int]
    text: str


class ScoreWindow(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    from_date: str = Field(alias="from")
    to_date: str = Field(alias="to")
    eligible_videos: int


class Factor(BaseModel):
    """One measurement pushing a candidate up or down, with its size."""

    feature: str
    label: str
    value: float
    display_value: str
    impact: float
    detail: str
    channel_top_median: float | None = None
    channel_bottom_median: float | None = None


class ScoreResponse(BaseModel):
    # "predictive" only when the G6 release gate passed; otherwise "diagnostic".
    mode: str = "predictive"
    # Absent whenever the service declines to place the candidate.
    position: Position | None = None
    confidence: str
    observations: list[str] = Field(default_factory=list)
    strengths: list[Factor] = Field(default_factory=list)
    weaknesses: list[Factor] = Field(default_factory=list)
    # "model_contribution" when the numbers come from the model's own weights,
    # "channel_history" when they come from the observed lift table.
    factor_basis: str = "channel_history"
    detected: dict[str, Any] = Field(default_factory=dict)
    abstain: bool = False
    abstain_reason: str | None = None
    # True when a failed release gate is being deliberately bypassed.
    gate_override: bool = False
    override_notice: str | None = None
    model_version: str = "3.2.0"
    profile_version: str
    window: ScoreWindow
    caveat: str = (
        "Based on view-count patterns, not click-through rate or causal effect."
    )


class CompareDifference(BaseModel):
    feature: str
    label: str
    a: float
    b: float
    difference: float


class Advantage(BaseModel):
    """A measurement on which one option beats the other."""

    feature: str
    label: str
    a_value: str
    b_value: str
    impact: float
    detail: str


class CompareResponse(BaseModel):
    verdict: str
    pairwise_preference_probability: float | None = None
    threshold: float = 0.60
    abstain: bool = False
    abstain_reason: str | None = None
    detected_a: dict[str, Any] = Field(default_factory=dict)
    detected_b: dict[str, Any] = Field(default_factory=dict)
    differences: list[CompareDifference] = Field(default_factory=list)
    a_advantages: list[Advantage] = Field(default_factory=list)
    b_advantages: list[Advantage] = Field(default_factory=list)
    gate_override: bool = False
    override_notice: str | None = None
    model_version: str = "3.2.0"
    caveat: str = "A model preference, not a guarantee of video performance."


class V2AnalysisResponse(BaseModel):
    version: str
    rubric: dict[str, Any]
    channel_context: dict[str, Any]
    performance_prediction: dict[str, Any]
    overlays: dict[str, Any]
    observations: list[str] = Field(default_factory=list)
    evidence: dict[str, Any]


class V2RankingResponse(BaseModel):
    version: str
    shared_context: dict[str, Any]
    candidates: list[dict[str, Any]]
    rubric_ranking: dict[str, Any]
    criterion_difference_heatmap: list[dict[str, Any]]
    performance_prediction: dict[str, Any]
    evidence: dict[str, Any]


class V2ProfileResponse(BaseModel):
    version: str
    channel: dict[str, Any]
    niche: str
    uploads: list[dict[str, Any]]
    counts: dict[str, int]
    rubric: dict[str, Any]
    channel_context: dict[str, Any]
    performance_prediction: dict[str, Any]


class V3Summary(BaseModel):
    state: str
    headline: str
    explanation: str
    limitation: str


class V3Framework(BaseModel):
    version: str
    source_rubric_version: str
    score: float | None
    coverage: float
    minimum_coverage: float
    band: str
    available: bool
    withheld_reason: str | None = None
    reference: dict[str, Any]
    criteria: list[dict[str, Any]]
    unusual_candidate: bool = False
    recognition: dict[str, Any] | None = None
    semantic_model: dict[str, Any] | None = None


class V3CategoryContext(BaseModel):
    requested_category: str
    requested_label: str
    reference_category: str
    reference_label: str
    fallback_used: bool
    fallback_reason: str | None = None
    percentile: float | None
    reference_rows: int
    reference_channels: int


class V3PerformancePrediction(BaseModel):
    available: bool
    mode: str
    headline: str
    reason: str | None = None
    relative_lift: dict[str, Any] | None = None
    class_probabilities: dict[str, float] | None = None
    predicted_class: str | None = None
    feature_coverage: float | None = None
    earlier_uploads_used: int
    model_version: str | None = None
    release_artifact: str
    release_gate_passed: bool
    caveat: str


class V3Recommendation(BaseModel):
    criterion: str
    title: str
    direction: str
    evidence_target: str
    visual_evidence: list[str] = Field(default_factory=list)


class V3AnalysisResponse(BaseModel):
    version: str
    summary: V3Summary
    framework: V3Framework
    category_context: V3CategoryContext
    performance_prediction: V3PerformancePrediction
    recommendations: list[V3Recommendation] = Field(default_factory=list)
    overlays: dict[str, Any]
    evidence: dict[str, Any]


class V5Summary(BaseModel):
    state: str
    headline: str
    explanation: str
    limitation: str


class V5Framework(BaseModel):
    version: str
    source_rubric_version: str
    score: float | None
    coverage: float
    minimum_coverage: float
    band: str
    available: bool
    withheld_reason: str | None = None
    reference: dict[str, Any]
    criteria: list[dict[str, Any]]
    unusual_candidate: bool = False
    recognition: dict[str, Any] | None = None
    semantic_model: dict[str, Any] | None = None


class V5CategoryContext(BaseModel):
    requested_category: str
    requested_label: str
    reference_category: str
    reference_label: str
    fallback_used: bool
    fallback_reason: str | None = None
    percentile: float | None
    reference_rows: int
    reference_channels: int


class V5Recommendation(BaseModel):
    criterion: str
    title: str
    direction: str
    evidence_target: str
    visual_evidence: list[str] = Field(default_factory=list)


class V5ExperimentalCategorySuggestion(BaseModel):
    category_id: str
    label: str
    probability: float


class V5ExperimentalClassification(BaseModel):
    suggestions: list[V5ExperimentalCategorySuggestion]
    macro_f1: float
    balanced_accuracy: float
    calibration_temperature: float | None = None
    expected_calibration_error: float | None = None
    interval: dict[str, Any] | None = None
    caveat: str


class V5ExperimentalRegressionValidation(BaseModel):
    r2: float
    mae: float
    spearman: float
    pairwise_accuracy: float
    interval: dict[str, Any] | None = None


class V5ExperimentalRegression(BaseModel):
    estimate_log_ratio: float
    direction: str
    decision_grade: bool
    validation: V5ExperimentalRegressionValidation
    caveat: str


class V5ExperimentalModel(BaseModel):
    available: bool
    status: str
    version: str
    reason: str | None = None
    classification: V5ExperimentalClassification | None = None
    category_fit: dict[str, Any] | None = None
    convention_gap: dict[str, Any] | None = None
    regression: V5ExperimentalRegression | None = None
    feature_coverage: float | None = None
    missing_features: list[str] = Field(default_factory=list)
    decision_role: str
    rubric_affected: bool
    artifacts: dict[str, dict[str, str]] = Field(default_factory=dict)


class V5Verdict(BaseModel):
    headline: str
    category_state: str
    channel_state: str
    limitation: str


class V5Typicality(BaseModel):
    label: str
    counts: dict[str, Any] | None = None
    state: str
    reference_rows: int | None = None
    reference_channels: int | None = None
    fallback_used: bool = False
    sentence: str | None = None


class V5Report(BaseModel):
    """The creator-facing report, ordered as the interface renders it."""

    verdict: V5Verdict
    category_typicality: V5Typicality
    channel_typicality: dict[str, Any] | None = None
    convention_gap: dict[str, Any] | None = None
    category_fit: dict[str, Any] | None = None
    checks: list[dict[str, Any]] = Field(default_factory=list)
    observations: list[V5Recommendation] = Field(default_factory=list)


class V5AnalysisResponse(BaseModel):
    version: str
    report: V5Report
    technical: dict[str, Any] = Field(default_factory=dict)
    summary: V5Summary
    framework: V5Framework
    category_context: V5CategoryContext
    experimental_model: V5ExperimentalModel | None = None
    recommendations: list[V5Recommendation] = Field(default_factory=list)
    overlays: dict[str, Any]
    evidence: dict[str, Any]


class AttentionDriver(BaseModel):
    feature: str
    label: str
    effect: float
    direction: str
    sentence: str


class AttentionDeviceScore(BaseModel):
    device: str
    score: float
    interval: tuple[float, float]
    band: str
    confidence: str
    summary: str
    rank_statement: str
    drivers: list[AttentionDriver] = Field(default_factory=list)
    recommendation: str
    completed_sessions: int
    choice_trials: int
    validation: dict[str, Any]


class AttentionStudySummary(BaseModel):
    study_version: str
    completed_participants: int
    completed_sessions: int
    choice_trials: int
    stimuli: int
    selected_by_category: dict[str, int]
    question: str
    target: str


class AttentionScoreResponse(BaseModel):
    available: bool
    status: str
    model_version: str
    study: AttentionStudySummary
    reference: dict[str, Any]
    mobile: AttentionDeviceScore
    desktop: AttentionDeviceScore
    limitation: str
    title_used: bool
    position_controlled_during_training: bool
    quality_score_affected: bool
    performance_labels_used: bool


class AttentionPairDevice(BaseModel):
    device: str
    verdict: str
    headline: str
    score_a: float
    score_b: float
    score_gap: float
    bootstrap_lean_to_a: float
    confidence: str
    reasons: list[str] = Field(default_factory=list)
    recommendation: str


class AttentionCompareResponse(BaseModel):
    available: bool
    status: str
    model_version: str
    mobile: AttentionPairDevice
    desktop: AttentionPairDevice
    limitation: str
    title_used: bool
    position_controlled_during_training: bool
    quality_score_affected: bool
    performance_labels_used: bool


# ProfileResponse references ScoreWindow before it is defined; resolve the
# forward reference now that the whole module is loaded.
ProfileResponse.model_rebuild()
