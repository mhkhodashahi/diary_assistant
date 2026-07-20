from datetime import date, datetime, timezone
from enum import Enum
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field


class FindingCategory(str, Enum):
    attention = "attention"
    economic_risk = "economic_risk"
    milk_quality_risk = "milk_quality_risk"
    declining_performance = "declining_performance"
    data_quality = "data_quality"


class FindingSeverity(str, Enum):
    monitor = "monitor"
    review = "review"
    urgent = "urgent"


class AlertPattern(str, Enum):
    new = "new"
    repeated = "repeated"
    chronic = "chronic"
    worsening = "worsening"
    improving = "improving"
    recovered = "recovered"
    fluctuating = "fluctuating"


class ObservationMetricRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    cow_observation_id: UUID
    farm_id: UUID
    cow_id: str
    observation_date: date
    actual_milk_kg: float | None = None
    milk_kg_previous: float | None = None
    milk_kg_rolling_3: float | None = None
    milk_kg_rolling_5: float | None = None
    milk_kg_change_from_previous: float | None = None
    milk_kg_change_from_rolling_3: float | None = None
    scc_previous: int | None = None
    scc_rolling_3: float | None = None
    scc_rolling_5: float | None = None
    scc_change_from_previous: int | None = None
    scc_change_from_rolling_3: float | None = None
    protein_pct_previous: float | None = None
    protein_pct_rolling_3: float | None = None
    protein_pct_rolling_5: float | None = None
    protein_pct_change_from_previous: float | None = None
    fat_protein_ratio_rolling_3: float | None = None
    fat_protein_ratio_rolling_5: float | None = None
    urea_rolling_3: float | None = None
    urea_rolling_5: float | None = None
    estimated_daily_margin: float | None = None
    estimated_daily_margin_rolling_3: float | None = None
    estimated_daily_margin_rolling_5: float | None = None
    expected_milk_kg: float | None = None
    milk_gap_kg: float | None = None
    milk_loss_kg: float | None = None
    milk_loss_pct: float | None = None
    estimated_revenue_loss: float | None = None
    revenue_loss_eur_per_day: float | None = None
    recoverable_loss_estimate: float | None = None
    confidence_level: str = "medium"
    confidence_note: str | None = None
    model_name: str | None = None
    model_version: str | None = None
    cow_baseline_milk_kg: float | None = None
    cow_baseline_scc: float | None = None
    cow_baseline_protein_pct: float | None = None
    herd_percentile_milk_similar_context: float | None = None
    herd_percentile_scc_similar_context: float | None = None
    herd_percentile_margin_similar_context: float | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class AnalysisFindingRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID = Field(default_factory=uuid4)
    farm_id: UUID
    cow_id: str | None = None
    observation_id: UUID | None = None
    rule_id: str
    message_code: str
    category: FindingCategory
    severity: FindingSeverity
    pattern: AlertPattern | None = None
    risk_score: float | None = Field(default=None, ge=0, le=100)
    actionability_score: float | None = Field(default=None, ge=0, le=100)
    economic_impact_estimate: float | None = None
    evidence_json: dict[str, object] = Field(default_factory=dict)
    thresholds_json: dict[str, object] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class CowAttentionSummary(BaseModel):
    cow_id: str
    observation_date: date
    days_in_milk: int | None = None
    lactation_stage: str | None = None
    severity: FindingSeverity
    total_findings: int
    max_risk_score: float
    priority_score: float = 0
    categories: list[FindingCategory]
    patterns: list[AlertPattern]
    actual_milk_kg: float | None = None
    expected_milk_kg: float | None = None
    milk_gap_kg: float | None = None
    milk_loss_kg: float | None = None
    milk_loss_pct: float | None = None
    estimated_revenue_loss: float | None = None
    revenue_loss_eur_per_day: float | None = None
    recoverable_loss_estimate: float | None = None
    estimated_daily_margin: float | None = None
    confidence_level: str = "medium"
    confidence_note: str | None = None
    main_reason: str | None = None
    suggested_action: str | None = None
    findings: list[AnalysisFindingRecord] = Field(default_factory=list)


class CowPerformanceSummary(BaseModel):
    cow_id: str
    observation_date: date
    days_in_milk: int | None = None
    lactation_stage: str | None = None
    severity: FindingSeverity
    findings_count: int = 0
    max_risk_score: float = 0
    milk_kg: float | None = None
    expected_milk_kg: float | None = None
    milk_gap_kg: float | None = None
    milk_loss_kg: float | None = None
    milk_loss_pct: float | None = None
    estimated_revenue_loss: float | None = None
    revenue_loss_eur_per_day: float | None = None
    recoverable_loss_estimate: float | None = None
    somatic_cell_count: int | None = None
    protein_pct: float | None = None
    estimated_daily_margin: float | None = None
    confidence_level: str = "medium"
    performance_score: float = 0


class FarmBottleneckSummary(BaseModel):
    rule_id: str
    message_code: str
    category: FindingCategory
    severity: FindingSeverity
    affected_cows: int
    finding_count: int
    average_risk_score: float
    economic_impact_estimate: float | None = None
    evidence_json: dict[str, object] = Field(default_factory=dict)


class FarmAnalysisSummary(BaseModel):
    cows_analyzed: int
    latest_observation_date: date | None = None
    urgent_cows: int = 0
    review_cows: int = 0
    monitor_items: int = 0
    total_estimated_daily_margin: float | None = None
    average_estimated_daily_margin: float | None = None
    recoverable_loss_estimate: float | None = None
    negative_margin_cows: int = 0
    below_expected_milk_cows: int = 0
    positive_margin_declining_cows: int = 0


class HerdMilkSeriesPoint(BaseModel):
    observation_date: date
    actual_milk_kg: float
    expected_milk_kg: float
    milk_gap_kg: float


class WeeklyRoiSummary(BaseModel):
    week_start: date
    week_end: date
    detected_recoverable_loss: float
    actions_completed: int
    cows_improved_after_action: int
    estimated_value_recovered: float
    unresolved_cows: int
    next_week_bottlenecks: list[FarmBottleneckSummary] = Field(default_factory=list)


class FarmAnalysisResponse(BaseModel):
    generated_at: datetime
    observations_analyzed: int
    summary: FarmAnalysisSummary | None = None
    cows_needing_attention: list[CowAttentionSummary] = Field(default_factory=list)
    cow_snapshots: list[CowPerformanceSummary] = Field(default_factory=list)
    herd_milk_series: list[HerdMilkSeriesPoint] = Field(default_factory=list)
    bottleneck: FarmBottleneckSummary | None = None
    findings: list[AnalysisFindingRecord] = Field(default_factory=list)


class CowAnalysisResponse(BaseModel):
    generated_at: datetime
    cow_id: str
    latest_observation_date: date | None = None
    metrics: list[ObservationMetricRecord] = Field(default_factory=list)
    findings: list[AnalysisFindingRecord] = Field(default_factory=list)
