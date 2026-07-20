from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import date, datetime, timedelta, timezone
from statistics import mean
from uuid import NAMESPACE_URL, UUID, uuid5

from backend.app.domain.analysis import (
    AlertPattern,
    AnalysisFindingRecord,
    CowAnalysisResponse,
    CowAttentionSummary,
    CowPerformanceSummary,
    FarmAnalysisResponse,
    FarmAnalysisSummary,
    FarmBottleneckSummary,
    FindingCategory,
    FindingSeverity,
    HerdMilkSeriesPoint,
    ObservationMetricRecord,
    WeeklyRoiSummary,
)
from backend.app.domain.imports import CowObservation
from backend.app.domain.performance import MilkLossEstimate
from backend.app.domain.settings import FarmRuleSettingsRead, FarmSettingsRead
from backend.app.domain.tasks import AssistantTaskRecord, TaskStatus
from backend.app.repositories.analysis import AnalysisRepository
from backend.app.repositories.settings import SettingsRepository
from backend.app.services.analysis_rules import classify_pattern, default_actionability, expected_milk_threshold, severity_rank
from backend.app.services.analysis_strategies import BottleneckSummarizer, CowAttentionRankingStrategy
from backend.app.services.economics import calculate_margin_components
from backend.app.services.lactation_expectations import LactationExpectationModel


def _average(values: Iterable[float | int | None]) -> float | None:
    cleaned = [float(value) for value in values if value is not None]
    if not cleaned:
        return None
    return round(mean(cleaned), 2)


def _last_value(values: Sequence[float | int | None]) -> float | int | None:
    for value in reversed(values):
        if value is not None:
            return value
    return None


def _difference(current: float | int | None, previous: float | int | None) -> float | int | None:
    if current is None or previous is None:
        return None
    delta = current - previous
    if isinstance(current, int) and isinstance(previous, int):
        return int(delta)
    return round(float(delta), 2)


def _percentile_rank(sorted_values: Sequence[float], value: float) -> float:
    if len(sorted_values) <= 1:
        return 50.0
    position = sorted_values.index(value)
    return round((position / (len(sorted_values) - 1)) * 100, 2)


class FarmAnalysisService:
    def __init__(self, repository: AnalysisRepository, settings_repository: SettingsRepository):
        self._repository = repository
        self._settings_repository = settings_repository
        self._attention_ranking = CowAttentionRankingStrategy()
        self._bottleneck_summarizer = BottleneckSummarizer()

    async def run_analysis(self, farm_id: UUID) -> FarmAnalysisResponse:
        observations = await self._repository.list_observations(farm_id)
        if not observations:
            return FarmAnalysisResponse(generated_at=datetime.now(timezone.utc), observations_analyzed=0)

        farm_settings = await self._settings_repository.get_farm_settings(farm_id)
        rule_settings = await self._settings_repository.get_rule_settings(farm_id)
        metrics = self._build_metrics(observations, farm_settings)
        findings = self._build_findings(observations, metrics, rule_settings)
        persisted_metrics = await self._repository.replace_metrics(farm_id, metrics)
        persisted_findings = await self._repository.replace_findings(farm_id, findings)
        generated_at = datetime.now(timezone.utc)

        latest_attention = self._build_attention_summaries(observations, persisted_metrics, persisted_findings)
        bottleneck = self._build_bottleneck(persisted_findings)
        latest_findings = self._latest_findings_by_cow(observations, persisted_findings)
        summary = self._build_summary(observations, persisted_metrics, latest_attention, persisted_findings)
        cow_snapshots = self._build_cow_snapshots(observations, persisted_metrics, persisted_findings)
        return FarmAnalysisResponse(
            generated_at=generated_at,
            observations_analyzed=len(observations),
            summary=summary,
            cows_needing_attention=latest_attention,
            cow_snapshots=cow_snapshots,
            herd_milk_series=self._build_herd_milk_series(persisted_metrics),
            bottleneck=bottleneck,
            findings=latest_findings,
        )

    async def get_latest_analysis(self, farm_id: UUID) -> FarmAnalysisResponse:
        observations = await self._repository.list_observations(farm_id)
        if not observations:
            return FarmAnalysisResponse(generated_at=datetime.now(timezone.utc), observations_analyzed=0)

        metrics = await self._repository.list_metrics(farm_id)
        findings = await self._repository.list_findings(farm_id)
        generated_at = max(
            [metric.updated_at for metric in metrics] + [finding.created_at for finding in findings],
            default=datetime.now(timezone.utc),
        )
        latest_attention = self._build_attention_summaries(observations, metrics, findings)
        latest_findings = self._latest_findings_by_cow(observations, findings)
        return FarmAnalysisResponse(
            generated_at=generated_at,
            observations_analyzed=len(observations),
            summary=self._build_summary(observations, metrics, latest_attention, findings),
            cows_needing_attention=latest_attention,
            cow_snapshots=self._build_cow_snapshots(observations, metrics, findings),
            herd_milk_series=self._build_herd_milk_series(metrics),
            bottleneck=self._build_bottleneck(findings),
            findings=latest_findings,
        )

    async def analyze_farm(self, farm_id: UUID) -> FarmAnalysisResponse:
        return await self.run_analysis(farm_id)

    async def analyze_cow(self, farm_id: UUID, cow_id: str) -> CowAnalysisResponse:
        observations = await self._repository.list_observations(farm_id)
        if not observations:
            return CowAnalysisResponse(generated_at=datetime.now(timezone.utc), cow_id=cow_id)

        cow_observations = [observation for observation in observations if observation.cow_id == cow_id]
        if not cow_observations:
            return CowAnalysisResponse(generated_at=datetime.now(timezone.utc), cow_id=cow_id)

        metrics = await self._repository.list_metrics(farm_id, cow_id=cow_id)
        findings = await self._repository.list_findings(farm_id, cow_id=cow_id)
        latest_observation_date = max(observation.observation_date for observation in cow_observations)
        return CowAnalysisResponse(
            generated_at=max(
                [metric.updated_at for metric in metrics] + [finding.created_at for finding in findings],
                default=datetime.now(timezone.utc),
            ),
            cow_id=cow_id,
            latest_observation_date=latest_observation_date,
            metrics=sorted(metrics, key=lambda item: item.observation_date, reverse=True),
            findings=sorted(findings, key=lambda item: item.created_at, reverse=True),
        )

    async def build_weekly_roi_summary(
        self,
        farm_id: UUID,
        tasks: Sequence[AssistantTaskRecord],
        *,
        today: date | None = None,
    ) -> WeeklyRoiSummary:
        analysis = await self.get_latest_analysis(farm_id)
        current_day = today or datetime.now(timezone.utc).date()
        week_start = current_day - timedelta(days=current_day.weekday())
        week_end = week_start + timedelta(days=6)
        completed_tasks = [
            task
            for task in tasks
            if task.status == TaskStatus.completed and week_start <= task.updated_at.date() <= week_end
        ]
        improved_cows = {
            finding.cow_id
            for finding in analysis.findings
            if finding.cow_id and finding.pattern in {AlertPattern.improving, AlertPattern.recovered}
        }
        value_recovered = round(
            sum(
                float(task.evidence_json.get("recoverable_loss_estimate") or 0)
                for task in completed_tasks
            ),
            2,
        )
        next_bottlenecks = self._bottleneck_summarizer.build_all(analysis.findings)[:3]
        return WeeklyRoiSummary(
            week_start=week_start,
            week_end=week_end,
            detected_recoverable_loss=(
                analysis.summary.recoverable_loss_estimate
                if analysis.summary and analysis.summary.recoverable_loss_estimate is not None
                else 0.0
            ),
            actions_completed=len(completed_tasks),
            cows_improved_after_action=len(improved_cows),
            estimated_value_recovered=value_recovered,
            unresolved_cows=len({cow.cow_id for cow in analysis.cows_needing_attention}),
            next_week_bottlenecks=next_bottlenecks,
        )

    def _build_metrics(
        self,
        observations: Sequence[CowObservation],
        farm_settings: FarmSettingsRead,
    ) -> list[ObservationMetricRecord]:
        metrics: list[ObservationMetricRecord] = []
        by_cow: dict[str, list[CowObservation]] = defaultdict(list)
        for observation in observations:
            by_cow[observation.cow_id].append(observation)

        latest_by_cow: dict[str, CowObservation] = {}
        for cow_id, items in by_cow.items():
            items.sort(key=lambda item: (item.observation_date, item.days_in_milk, item.id))
            latest_by_cow[cow_id] = items[-1]

        herd_context_values: dict[tuple[str | None, str], list[tuple[str, float]]] = defaultdict(list)
        for cow_id, latest in latest_by_cow.items():
            context = (latest.lactation_stage, "milk")
            if latest.milk_kg is not None:
                herd_context_values[context].append((cow_id, latest.milk_kg))
            context = (latest.lactation_stage, "scc")
            if latest.somatic_cell_count is not None:
                herd_context_values[context].append((cow_id, float(latest.somatic_cell_count)))

        latest_margin_by_cow: dict[str, float] = {}
        for cow_id, items in by_cow.items():
            latest = items[-1]
            margin = self._estimated_margin(latest, farm_settings)
            if margin is not None:
                latest_margin_by_cow[cow_id] = margin
                herd_context_values[(latest.lactation_stage, "margin")].append((cow_id, margin))

        expectation_model = LactationExpectationModel(observations)

        for cow_id, items in by_cow.items():
            milk_history: list[float | None] = []
            scc_history: list[int | None] = []
            protein_history: list[float | None] = []
            ratio_history: list[float | None] = []
            urea_history: list[float | None] = []
            margin_history: list[float | None] = []

            for observation in items:
                current_margin = self._estimated_margin(observation, farm_settings)
                previous_milk = _last_value(milk_history)
                previous_scc = _last_value(scc_history)
                previous_protein = _last_value(protein_history)
                previous_margin_avg = _average(margin_history[-3:])

                milk_history.append(observation.milk_kg)
                scc_history.append(observation.somatic_cell_count)
                protein_history.append(observation.protein_pct)
                ratio_history.append(observation.fat_protein_ratio)
                urea_history.append(observation.urea)
                margin_history.append(current_margin)

                latest_observation = latest_by_cow[cow_id]
                context_stage = latest_observation.lactation_stage
                milk_values = sorted(value for _, value in herd_context_values.get((context_stage, "milk"), []))
                scc_values = sorted(value for _, value in herd_context_values.get((context_stage, "scc"), []))
                margin_values = sorted(value for _, value in herd_context_values.get((context_stage, "margin"), []))

                expected = expectation_model.predict(observation)
                milk_loss = MilkLossEstimate.from_actual_expected(
                    actual_milk_kg=observation.milk_kg,
                    expected_milk_kg=expected.expected_milk_kg,
                    milk_price_per_kg=farm_settings.milk_price_per_kg,
                )

                metrics.append(
                    ObservationMetricRecord(
                        cow_observation_id=observation.id,
                        farm_id=observation.farm_id,
                        cow_id=observation.cow_id,
                        observation_date=observation.observation_date,
                        actual_milk_kg=observation.milk_kg,
                        milk_kg_previous=previous_milk if isinstance(previous_milk, float) else None,
                        milk_kg_rolling_3=_average(milk_history[-3:]),
                        milk_kg_rolling_5=_average(milk_history[-5:]),
                        milk_kg_change_from_previous=_difference(observation.milk_kg, previous_milk),
                        milk_kg_change_from_rolling_3=_difference(observation.milk_kg, _average(milk_history[:-1][-3:])),
                        scc_previous=previous_scc if isinstance(previous_scc, int) else None,
                        scc_rolling_3=_average(scc_history[-3:]),
                        scc_rolling_5=_average(scc_history[-5:]),
                        scc_change_from_previous=_difference(observation.somatic_cell_count, previous_scc),
                        scc_change_from_rolling_3=_difference(
                            observation.somatic_cell_count,
                            _average(scc_history[:-1][-3:]),
                        ),
                        protein_pct_previous=previous_protein if isinstance(previous_protein, float) else None,
                        protein_pct_rolling_3=_average(protein_history[-3:]),
                        protein_pct_rolling_5=_average(protein_history[-5:]),
                        protein_pct_change_from_previous=_difference(observation.protein_pct, previous_protein),
                        fat_protein_ratio_rolling_3=_average(ratio_history[-3:]),
                        fat_protein_ratio_rolling_5=_average(ratio_history[-5:]),
                        urea_rolling_3=_average(urea_history[-3:]),
                        urea_rolling_5=_average(urea_history[-5:]),
                        estimated_daily_margin=current_margin,
                        estimated_daily_margin_rolling_3=_average(margin_history[-3:]),
                        estimated_daily_margin_rolling_5=_average(margin_history[-5:]),
                        expected_milk_kg=milk_loss.expected_milk_kg,
                        milk_gap_kg=milk_loss.milk_gap_kg,
                        milk_loss_kg=milk_loss.milk_loss_kg,
                        milk_loss_pct=milk_loss.milk_loss_pct,
                        estimated_revenue_loss=milk_loss.revenue_loss_eur_per_day,
                        revenue_loss_eur_per_day=milk_loss.revenue_loss_eur_per_day,
                        recoverable_loss_estimate=milk_loss.recoverable_loss(current_margin),
                        confidence_level=expected.confidence_level,
                        confidence_note=expected.confidence_note,
                        model_name=expected.model_name,
                        model_version=expected.model_version,
                        cow_baseline_milk_kg=_average(milk_history[-5:]),
                        cow_baseline_scc=_average(scc_history[-5:]),
                        cow_baseline_protein_pct=_average(protein_history[-5:]),
                        herd_percentile_milk_similar_context=(
                            _percentile_rank(milk_values, latest_observation.milk_kg)
                            if latest_observation.milk_kg is not None and milk_values
                            else None
                        ),
                        herd_percentile_scc_similar_context=(
                            _percentile_rank(scc_values, float(latest_observation.somatic_cell_count))
                            if latest_observation.somatic_cell_count is not None and scc_values
                            else None
                        ),
                        herd_percentile_margin_similar_context=(
                            _percentile_rank(margin_values, latest_margin_by_cow[cow_id])
                            if cow_id in latest_margin_by_cow and margin_values
                            else None
                        ),
                    )
                )

                if previous_margin_avg is not None:
                    metrics[-1].estimated_daily_margin_rolling_3 = round(
                        metrics[-1].estimated_daily_margin_rolling_3 or previous_margin_avg,
                        2,
                    )

        return metrics

    def _build_findings(
        self,
        observations: Sequence[CowObservation],
        metrics: Sequence[ObservationMetricRecord],
        rules: FarmRuleSettingsRead,
    ) -> list[AnalysisFindingRecord]:
        metric_by_observation_id = {metric.cow_observation_id: metric for metric in metrics}
        findings: list[AnalysisFindingRecord] = []
        by_cow: dict[str, list[CowObservation]] = defaultdict(list)
        for observation in observations:
            by_cow[observation.cow_id].append(observation)

        for cow_observations in by_cow.values():
            cow_observations.sort(key=lambda item: (item.observation_date, item.days_in_milk, item.id))
            scc_states: list[bool] = []
            milk_states: list[bool] = []
            protein_states: list[bool] = []
            margin_states: list[bool] = []

            for index, observation in enumerate(cow_observations):
                metric = metric_by_observation_id[observation.id]
                findings.extend(
                    self._build_observation_findings(
                        observation,
                        metric,
                        rules,
                        index=index,
                        scc_states=scc_states,
                        milk_states=milk_states,
                        protein_states=protein_states,
                        margin_states=margin_states,
                    )
                )

        return findings

    def _build_observation_findings(
        self,
        observation: CowObservation,
        metric: ObservationMetricRecord,
        rules: FarmRuleSettingsRead,
        *,
        index: int,
        scc_states: list[bool],
        milk_states: list[bool],
        protein_states: list[bool],
        margin_states: list[bool],
    ) -> list[AnalysisFindingRecord]:
        findings: list[AnalysisFindingRecord] = []

        current_scc = observation.somatic_cell_count
        scc_active = current_scc is not None and current_scc >= rules.high_scc_threshold
        previous_scc_active = scc_states[-1] if scc_states else False
        if current_scc is not None and (scc_active or previous_scc_active):
            severe = current_scc >= rules.severe_scc_threshold
            very_high = current_scc >= rules.very_high_scc_threshold
            worsening = (metric.scc_change_from_previous or 0) > 0
            improving = (metric.scc_change_from_previous or 0) < 0
            pattern = classify_pattern(
                [*scc_states, scc_active],
                current_active=scc_active,
                previous_active=previous_scc_active,
                worsening=worsening,
                improving=improving,
            )
            severity = FindingSeverity.urgent if severe or very_high else FindingSeverity.review
            if pattern == AlertPattern.recovered:
                severity = FindingSeverity.monitor
            risk_score = min(
                100.0,
                (90.0 if severe else 80.0 if very_high else 62.0)
                + (10.0 if pattern in {AlertPattern.repeated, AlertPattern.chronic} else 0.0)
                + (6.0 if worsening else 0.0),
            )
            findings.append(
                self._finding(
                    observation,
                    rule_id="scc_risk",
                    message_code="analysis.scc_risk",
                    category=FindingCategory.milk_quality_risk,
                    severity=severity,
                    pattern=pattern,
                    risk_score=risk_score,
                    actionability_score=default_actionability(FindingCategory.milk_quality_risk, severity),
                    economic_impact_estimate=None,
                    evidence_json={
                        "observation_date": observation.observation_date.isoformat(),
                        "somatic_cell_count": current_scc,
                        "threshold_high": rules.high_scc_threshold,
                        "threshold_very_high": rules.very_high_scc_threshold,
                        "threshold_severe": rules.severe_scc_threshold,
                        "previous_scc": metric.scc_previous,
                        "scc_rolling_3": metric.scc_rolling_3,
                        "scc_rolling_5": metric.scc_rolling_5,
                        "scc_change_from_previous": metric.scc_change_from_previous,
                        "scc_change_from_rolling_3": metric.scc_change_from_rolling_3,
                    },
                    thresholds_json={
                        "high_scc_threshold": rules.high_scc_threshold,
                        "very_high_scc_threshold": rules.very_high_scc_threshold,
                        "severe_scc_threshold": rules.severe_scc_threshold,
                    },
                )
            )
        scc_states.append(scc_active)

        milk_threshold = expected_milk_threshold(observation, rules)
        current_milk = observation.milk_kg
        expected_milk = metric.expected_milk_kg if metric.expected_milk_kg is not None else milk_threshold
        milk_active = current_milk is not None and not observation.dry and current_milk < expected_milk
        previous_milk_active = milk_states[-1] if milk_states else False
        if current_milk is not None and (milk_active or previous_milk_active):
            worsening = (metric.milk_kg_change_from_previous or 0) < 0
            improving = (metric.milk_kg_change_from_previous or 0) > 0
            pattern = classify_pattern(
                [*milk_states, milk_active],
                current_active=milk_active,
                previous_active=previous_milk_active,
                worsening=worsening,
                improving=improving,
            )
            deficit = metric.milk_loss_kg if metric.milk_loss_kg is not None else max(expected_milk - current_milk, 0)
            severity = FindingSeverity.review
            if deficit >= 5 or (
                metric.herd_percentile_milk_similar_context is not None
                and metric.herd_percentile_milk_similar_context <= 10
            ):
                severity = FindingSeverity.urgent
            if pattern == AlertPattern.recovered:
                severity = FindingSeverity.monitor
            risk_score = min(
                100.0,
                54.0
                + (deficit * 4.0)
                + (8.0 if pattern in {AlertPattern.repeated, AlertPattern.chronic} else 0.0)
                + (6.0 if worsening else 0.0),
            )
            findings.append(
                self._finding(
                    observation,
                    rule_id="low_milk",
                    message_code="analysis.low_milk",
                    category=FindingCategory.declining_performance,
                    severity=severity,
                    pattern=pattern,
                    risk_score=risk_score,
                    actionability_score=default_actionability(FindingCategory.declining_performance, severity),
                    economic_impact_estimate=metric.estimated_revenue_loss,
                    evidence_json={
                        "observation_date": observation.observation_date.isoformat(),
                        "milk_kg": current_milk,
                        "expected_milk_kg": expected_milk,
                        "milk_gap_kg": metric.milk_gap_kg,
                        "milk_loss_kg": metric.milk_loss_kg,
                        "milk_loss_pct": metric.milk_loss_pct,
                        "estimated_revenue_loss": metric.estimated_revenue_loss,
                        "revenue_loss_eur_per_day": metric.revenue_loss_eur_per_day,
                        "recoverable_loss_estimate": metric.recoverable_loss_estimate,
                        "milk_threshold": milk_threshold,
                        "lactation_stage": observation.lactation_stage,
                        "days_in_milk": observation.days_in_milk,
                        "confidence_level": metric.confidence_level,
                        "confidence_note": metric.confidence_note,
                        "model_name": metric.model_name,
                        "model_version": metric.model_version,
                        "previous_milk_kg": metric.milk_kg_previous,
                        "milk_kg_rolling_3": metric.milk_kg_rolling_3,
                        "milk_kg_rolling_5": metric.milk_kg_rolling_5,
                        "milk_kg_change_from_previous": metric.milk_kg_change_from_previous,
                        "herd_percentile_milk_similar_context": metric.herd_percentile_milk_similar_context,
                    },
                    thresholds_json={
                        "early_lactation_min_milk_kg": rules.early_lactation_min_milk_kg,
                        "mid_lactation_min_milk_kg": rules.mid_lactation_min_milk_kg,
                        "late_lactation_min_milk_kg": rules.late_lactation_min_milk_kg,
                    },
                )
            )
        milk_states.append(milk_active)

        current_protein = observation.protein_pct
        protein_active = current_protein is not None and current_protein < rules.low_protein_threshold
        previous_protein_active = protein_states[-1] if protein_states else False
        if current_protein is not None and (protein_active or previous_protein_active):
            worsening = (metric.protein_pct_change_from_previous or 0) < 0
            improving = (metric.protein_pct_change_from_previous or 0) > 0
            pattern = classify_pattern(
                [*protein_states, protein_active],
                current_active=protein_active,
                previous_active=previous_protein_active,
                worsening=worsening,
                improving=improving,
            )
            severity = FindingSeverity.review if protein_active else FindingSeverity.monitor
            risk_score = min(
                100.0,
                50.0
                + ((rules.low_protein_threshold - current_protein) * 22.0 if protein_active else 5.0)
                + (6.0 if pattern in {AlertPattern.repeated, AlertPattern.chronic} else 0.0),
            )
            findings.append(
                self._finding(
                    observation,
                    rule_id="low_protein",
                    message_code="analysis.low_protein",
                    category=FindingCategory.declining_performance,
                    severity=severity,
                    pattern=pattern,
                    risk_score=risk_score,
                    actionability_score=default_actionability(FindingCategory.declining_performance, severity),
                    economic_impact_estimate=None,
                    evidence_json={
                        "observation_date": observation.observation_date.isoformat(),
                        "protein_pct": current_protein,
                        "low_protein_threshold": rules.low_protein_threshold,
                        "good_protein_threshold": rules.good_protein_threshold,
                        "protein_pct_previous": metric.protein_pct_previous,
                        "protein_pct_rolling_3": metric.protein_pct_rolling_3,
                        "protein_pct_rolling_5": metric.protein_pct_rolling_5,
                    },
                    thresholds_json={
                        "low_protein_threshold": rules.low_protein_threshold,
                        "good_protein_threshold": rules.good_protein_threshold,
                    },
                )
            )
        protein_states.append(protein_active)

        current_margin = metric.estimated_daily_margin
        margin_active = current_margin is not None and current_margin < rules.low_margin_threshold
        previous_margin_active = margin_states[-1] if margin_states else False
        if current_margin is not None and (margin_active or previous_margin_active):
            worsening = (
                metric.estimated_daily_margin_rolling_3 is not None
                and current_margin < metric.estimated_daily_margin_rolling_3
            )
            improving = (
                metric.estimated_daily_margin_rolling_3 is not None
                and current_margin > metric.estimated_daily_margin_rolling_3
            )
            pattern = classify_pattern(
                [*margin_states, margin_active],
                current_active=margin_active,
                previous_active=previous_margin_active,
                worsening=worsening,
                improving=improving,
            )
            severity = FindingSeverity.urgent if current_margin < min(rules.low_margin_threshold - 3, -3) else FindingSeverity.review
            if pattern == AlertPattern.recovered:
                severity = FindingSeverity.monitor
            risk_score = min(
                100.0,
                58.0
                + (abs(current_margin - rules.low_margin_threshold) * 6.0 if margin_active else 4.0)
                + (8.0 if pattern in {AlertPattern.repeated, AlertPattern.chronic} else 0.0),
            )
            findings.append(
                self._finding(
                    observation,
                    rule_id="low_margin",
                    message_code="analysis.low_margin",
                    category=FindingCategory.economic_risk,
                    severity=severity,
                    pattern=pattern,
                    risk_score=risk_score,
                    actionability_score=default_actionability(FindingCategory.economic_risk, severity),
                    economic_impact_estimate=round(abs(current_margin), 2),
                    evidence_json={
                        "observation_date": observation.observation_date.isoformat(),
                        "estimated_daily_margin": current_margin,
                        "expected_milk_kg": metric.expected_milk_kg,
                        "milk_gap_kg": metric.milk_gap_kg,
                        "milk_loss_kg": metric.milk_loss_kg,
                        "revenue_loss_eur_per_day": metric.revenue_loss_eur_per_day,
                        "recoverable_loss_estimate": metric.recoverable_loss_estimate,
                        "confidence_level": metric.confidence_level,
                        "confidence_note": metric.confidence_note,
                        "model_name": metric.model_name,
                        "model_version": metric.model_version,
                        "estimated_daily_margin_rolling_3": metric.estimated_daily_margin_rolling_3,
                        "estimated_daily_margin_rolling_5": metric.estimated_daily_margin_rolling_5,
                        "herd_percentile_margin_similar_context": metric.herd_percentile_margin_similar_context,
                    },
                    thresholds_json={"low_margin_threshold": rules.low_margin_threshold},
                )
            )
        margin_states.append(margin_active)

        decline_active = (
            current_margin is not None
            and current_margin > rules.low_margin_threshold
            and metric.estimated_daily_margin_rolling_3 is not None
            and current_margin < metric.estimated_daily_margin_rolling_3
            and metric.milk_kg_change_from_previous is not None
            and metric.milk_kg_change_from_previous < 0
        )
        if decline_active and not margin_active:
            findings.append(
                self._finding(
                    observation,
                    rule_id="positive_margin_decline",
                    message_code="analysis.positive_margin_decline",
                    category=FindingCategory.declining_performance,
                    severity=FindingSeverity.review,
                    pattern=AlertPattern.worsening,
                    risk_score=min(
                        100.0,
                        48.0
                        + abs(metric.milk_kg_change_from_previous or 0) * 4.0
                        + abs(current_margin - (metric.estimated_daily_margin_rolling_3 or current_margin)) * 3.0,
                    ),
                    actionability_score=default_actionability(FindingCategory.declining_performance, FindingSeverity.review),
                    economic_impact_estimate=metric.recoverable_loss_estimate,
                    evidence_json={
                        "observation_date": observation.observation_date.isoformat(),
                        "estimated_daily_margin": current_margin,
                        "estimated_daily_margin_rolling_3": metric.estimated_daily_margin_rolling_3,
                        "milk_kg_change_from_previous": metric.milk_kg_change_from_previous,
                        "expected_milk_kg": metric.expected_milk_kg,
                        "milk_gap_kg": metric.milk_gap_kg,
                        "milk_loss_kg": metric.milk_loss_kg,
                        "milk_loss_pct": metric.milk_loss_pct,
                        "recoverable_loss_estimate": metric.recoverable_loss_estimate,
                        "revenue_loss_eur_per_day": metric.revenue_loss_eur_per_day,
                        "confidence_level": metric.confidence_level,
                        "confidence_note": metric.confidence_note,
                        "model_name": metric.model_name,
                        "model_version": metric.model_version,
                    },
                    thresholds_json={"low_margin_threshold": rules.low_margin_threshold},
                )
            )

        if observation.data_quality_flags:
            findings.append(
                self._finding(
                    observation,
                    rule_id="data_quality",
                    message_code="analysis.data_quality",
                    category=FindingCategory.data_quality,
                    severity=FindingSeverity.monitor,
                    pattern=AlertPattern.new,
                    risk_score=30.0,
                    actionability_score=30.0,
                    economic_impact_estimate=None,
                    evidence_json={
                        "observation_date": observation.observation_date.isoformat(),
                        "data_quality_flags": observation.data_quality_flags,
                        "confidence_level": metric.confidence_level,
                        "confidence_note": metric.confidence_note,
                    },
                    thresholds_json={},
                )
            )

        return findings

    @staticmethod
    def _estimated_margin(observation: CowObservation, farm_settings: FarmSettingsRead) -> float | None:
        if observation.milk_kg is None:
            return None
        _, _, _, _, _, margin = calculate_margin_components(
            farm_settings,
            milk_kg=observation.milk_kg,
            ration_group=observation.ration_group,
            feed_cost_eur=observation.feed_cost_eur,
            medicine_cost_eur=observation.medicine_cost_eur,
            vet_cost_eur=observation.vet_cost_eur,
            other_cost_eur=observation.other_cost_eur,
        )
        return margin

    @staticmethod
    def _finding(
        observation: CowObservation,
        *,
        rule_id: str,
        message_code: str,
        category: FindingCategory,
        severity: FindingSeverity,
        pattern: AlertPattern | None,
        risk_score: float,
        actionability_score: float,
        economic_impact_estimate: float | None,
        evidence_json: dict[str, object],
        thresholds_json: dict[str, object],
    ) -> AnalysisFindingRecord:
        return AnalysisFindingRecord(
            id=uuid5(
                NAMESPACE_URL,
                (
                    f"farm-analysis:{observation.farm_id}:{observation.cow_id}:"
                    f"{observation.observation_date.isoformat()}:{observation.id}:{rule_id}"
                ),
            ),
            farm_id=observation.farm_id,
            cow_id=observation.cow_id,
            observation_id=observation.id,
            rule_id=rule_id,
            message_code=message_code,
            category=category,
            severity=severity,
            pattern=pattern,
            risk_score=round(risk_score, 2),
            actionability_score=round(actionability_score, 2),
            economic_impact_estimate=economic_impact_estimate,
            evidence_json=evidence_json,
            thresholds_json=thresholds_json,
        )

    @staticmethod
    def _latest_findings_by_cow(
        observations: Sequence[CowObservation],
        findings: Sequence[AnalysisFindingRecord],
    ) -> list[AnalysisFindingRecord]:
        latest_observation_id_by_cow: dict[str, UUID] = {}
        for observation in observations:
            current = latest_observation_id_by_cow.get(observation.cow_id)
            if current is None:
                latest_observation_id_by_cow[observation.cow_id] = observation.id
                continue
            # last in ascending input wins
            latest_observation_id_by_cow[observation.cow_id] = observation.id

        latest_ids = set(latest_observation_id_by_cow.values())
        ordered = [
            finding
            for finding in findings
            if finding.observation_id in latest_ids
            and (finding.severity != FindingSeverity.monitor or finding.rule_id == "data_quality")
        ]
        ordered.sort(key=lambda item: (severity_rank(item.severity), item.risk_score or 0), reverse=True)
        return ordered

    def _build_attention_summaries(
        self,
        observations: Sequence[CowObservation],
        metrics: Sequence[ObservationMetricRecord],
        findings: Sequence[AnalysisFindingRecord],
    ) -> list[CowAttentionSummary]:
        latest_observation_by_cow: dict[str, CowObservation] = {}
        for observation in observations:
            latest_observation_by_cow[observation.cow_id] = observation
        metric_by_observation_id = {metric.cow_observation_id: metric for metric in metrics}

        findings_by_observation_id: dict[UUID, list[AnalysisFindingRecord]] = defaultdict(list)
        for finding in findings:
            if finding.observation_id is not None:
                findings_by_observation_id[finding.observation_id].append(finding)

        summaries: list[CowAttentionSummary] = []
        for cow_id, observation in latest_observation_by_cow.items():
            latest_findings = findings_by_observation_id.get(observation.id, [])
            if not latest_findings:
                continue
            highest = max(latest_findings, key=lambda item: (severity_rank(item.severity), item.risk_score or 0))
            if highest.severity == FindingSeverity.monitor and all(
                finding.rule_id == "data_quality" for finding in latest_findings
            ):
                continue
            metric = metric_by_observation_id.get(observation.id)
            priority_score = self._attention_ranking.score(observation, metric, latest_findings)
            main_reason = self._attention_ranking.main_reason(latest_findings)
            summaries.append(
                CowAttentionSummary(
                    cow_id=cow_id,
                    observation_date=observation.observation_date,
                    days_in_milk=observation.days_in_milk,
                    lactation_stage=observation.lactation_stage,
                    severity=highest.severity,
                    total_findings=len(latest_findings),
                    max_risk_score=round(max(finding.risk_score or 0 for finding in latest_findings), 2),
                    priority_score=priority_score,
                    categories=sorted({finding.category for finding in latest_findings}, key=str),
                    patterns=sorted({finding.pattern for finding in latest_findings if finding.pattern is not None}, key=str),
                    actual_milk_kg=observation.milk_kg,
                    expected_milk_kg=metric.expected_milk_kg if metric else None,
                    milk_gap_kg=metric.milk_gap_kg if metric else None,
                    milk_loss_kg=metric.milk_loss_kg if metric else None,
                    milk_loss_pct=metric.milk_loss_pct if metric else None,
                    estimated_revenue_loss=metric.estimated_revenue_loss if metric else None,
                    revenue_loss_eur_per_day=metric.revenue_loss_eur_per_day if metric else None,
                    recoverable_loss_estimate=metric.recoverable_loss_estimate if metric else None,
                    estimated_daily_margin=metric.estimated_daily_margin if metric else None,
                    confidence_level=metric.confidence_level if metric else "low",
                    confidence_note=metric.confidence_note if metric else "Limited by missing analysis metrics.",
                    main_reason=main_reason,
                    suggested_action=self._attention_ranking.suggested_action(main_reason),
                    findings=sorted(
                        latest_findings,
                        key=lambda item: (severity_rank(item.severity), item.risk_score or 0),
                        reverse=True,
                    ),
                )
            )
        summaries.sort(
            key=lambda item: (
                item.priority_score,
                item.recoverable_loss_estimate or 0,
                item.milk_loss_pct or 0,
                severity_rank(item.severity),
            ),
            reverse=True,
        )
        return summaries

    def _build_bottleneck(self, findings: Sequence[AnalysisFindingRecord]) -> FarmBottleneckSummary | None:
        return self._bottleneck_summarizer.build_primary(findings)

    def _build_cow_snapshots(
        self,
        observations: Sequence[CowObservation],
        metrics: Sequence[ObservationMetricRecord],
        findings: Sequence[AnalysisFindingRecord],
    ) -> list[CowPerformanceSummary]:
        latest_observation_by_cow: dict[str, CowObservation] = {}
        for observation in observations:
            latest_observation_by_cow[observation.cow_id] = observation

        metric_by_observation_id = {metric.cow_observation_id: metric for metric in metrics}
        findings_by_observation_id: dict[UUID, list[AnalysisFindingRecord]] = defaultdict(list)
        for finding in findings:
            if finding.observation_id is not None:
                findings_by_observation_id[finding.observation_id].append(finding)

        severity_penalty = {
            FindingSeverity.monitor: 0.0,
            FindingSeverity.review: 20.0,
            FindingSeverity.urgent: 45.0,
        }

        snapshots: list[CowPerformanceSummary] = []
        for cow_id, observation in latest_observation_by_cow.items():
            latest_findings = findings_by_observation_id.get(observation.id, [])
            highest = (
                max(latest_findings, key=lambda item: (severity_rank(item.severity), item.risk_score or 0))
                if latest_findings
                else None
            )
            metric = metric_by_observation_id.get(observation.id)
            max_risk = round(max((finding.risk_score or 0) for finding in latest_findings), 2) if latest_findings else 0.0
            margin = metric.estimated_daily_margin if metric else None
            priority_score = self._attention_ranking.score(observation, metric, latest_findings)
            performance_score = round(
                (margin or 0) * 12
                + (observation.milk_kg or 0)
                + ((observation.protein_pct or 0) * 8)
                - max_risk
                - priority_score
                - severity_penalty[highest.severity if highest else FindingSeverity.monitor],
                2,
            )
            snapshots.append(
                CowPerformanceSummary(
                    cow_id=cow_id,
                    observation_date=observation.observation_date,
                    days_in_milk=observation.days_in_milk,
                    lactation_stage=observation.lactation_stage,
                    severity=highest.severity if highest else FindingSeverity.monitor,
                    findings_count=len(latest_findings),
                    max_risk_score=max_risk,
                    milk_kg=observation.milk_kg,
                    expected_milk_kg=metric.expected_milk_kg if metric else None,
                    milk_gap_kg=metric.milk_gap_kg if metric else None,
                    milk_loss_kg=metric.milk_loss_kg if metric else None,
                    milk_loss_pct=metric.milk_loss_pct if metric else None,
                    estimated_revenue_loss=metric.estimated_revenue_loss if metric else None,
                    revenue_loss_eur_per_day=metric.revenue_loss_eur_per_day if metric else None,
                    recoverable_loss_estimate=metric.recoverable_loss_estimate if metric else None,
                    somatic_cell_count=observation.somatic_cell_count,
                    protein_pct=observation.protein_pct,
                    estimated_daily_margin=margin,
                    confidence_level=metric.confidence_level if metric else "low",
                    performance_score=performance_score,
                )
            )

        snapshots.sort(
            key=lambda item: (
                item.performance_score,
                item.estimated_daily_margin if item.estimated_daily_margin is not None else float("-inf"),
                item.milk_kg if item.milk_kg is not None else float("-inf"),
            ),
            reverse=True,
        )
        return snapshots

    @staticmethod
    def _build_summary(
        observations: Sequence[CowObservation],
        metrics: Sequence[ObservationMetricRecord],
        attention: Sequence[CowAttentionSummary],
        findings: Sequence[AnalysisFindingRecord],
    ) -> FarmAnalysisSummary:
        latest_observation_by_cow: dict[str, CowObservation] = {}
        for observation in observations:
            latest_observation_by_cow[observation.cow_id] = observation

        metric_by_observation_id = {metric.cow_observation_id: metric for metric in metrics}
        latest_margins: list[float] = []
        latest_recoverable_losses: list[float] = []
        negative_margin_cows = 0
        below_expected_milk_cows = 0
        positive_margin_declining_cows = 0
        for observation in latest_observation_by_cow.values():
            metric = metric_by_observation_id.get(observation.id)
            if metric and metric.estimated_daily_margin is not None:
                latest_margins.append(metric.estimated_daily_margin)
                if metric.estimated_daily_margin < 0:
                    negative_margin_cows += 1
            if metric and metric.recoverable_loss_estimate is not None:
                latest_recoverable_losses.append(metric.recoverable_loss_estimate)
            if metric and metric.milk_loss_kg is not None and metric.milk_loss_kg > 0:
                below_expected_milk_cows += 1
            if (
                metric
                and metric.estimated_daily_margin is not None
                and metric.estimated_daily_margin > 0
                and metric.estimated_daily_margin_rolling_3 is not None
                and metric.estimated_daily_margin < metric.estimated_daily_margin_rolling_3
                and metric.milk_kg_change_from_previous is not None
                and metric.milk_kg_change_from_previous < 0
            ):
                positive_margin_declining_cows += 1

        urgent_cows = sum(1 for item in attention if item.severity == FindingSeverity.urgent)
        review_cows = sum(1 for item in attention if item.severity == FindingSeverity.review)
        monitor_items = sum(1 for item in findings if item.severity == FindingSeverity.monitor)
        latest_observation_date = max(
            (observation.observation_date for observation in latest_observation_by_cow.values()),
            default=None,
        )

        total_margin = round(sum(latest_margins), 2) if latest_margins else None
        average_margin = round(sum(latest_margins) / len(latest_margins), 2) if latest_margins else None
        recoverable_loss = round(sum(latest_recoverable_losses), 2) if latest_recoverable_losses else None
        return FarmAnalysisSummary(
            cows_analyzed=len(latest_observation_by_cow),
            latest_observation_date=latest_observation_date,
            urgent_cows=urgent_cows,
            review_cows=review_cows,
            monitor_items=monitor_items,
            total_estimated_daily_margin=total_margin,
            average_estimated_daily_margin=average_margin,
            recoverable_loss_estimate=recoverable_loss,
            negative_margin_cows=negative_margin_cows,
            below_expected_milk_cows=below_expected_milk_cows,
            positive_margin_declining_cows=positive_margin_declining_cows,
        )

    @staticmethod
    def _build_herd_milk_series(metrics: Sequence[ObservationMetricRecord]) -> list[HerdMilkSeriesPoint]:
        totals_by_date: dict[date, dict[str, float]] = {}
        for metric in metrics:
            if metric.actual_milk_kg is None or metric.expected_milk_kg is None:
                continue
            totals = totals_by_date.setdefault(metric.observation_date, {"actual": 0.0, "expected": 0.0})
            totals["actual"] += metric.actual_milk_kg
            totals["expected"] += metric.expected_milk_kg

        return [
            HerdMilkSeriesPoint(
                observation_date=observation_date,
                actual_milk_kg=round(totals["actual"], 2),
                expected_milk_kg=round(totals["expected"], 2),
                milk_gap_kg=round(totals["expected"] - totals["actual"], 2),
            )
            for observation_date, totals in sorted(totals_by_date.items())[-14:]
        ]
