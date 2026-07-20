from collections import defaultdict
from collections.abc import Sequence

from backend.app.domain.analysis import (
    AlertPattern,
    AnalysisFindingRecord,
    FarmBottleneckSummary,
    FindingSeverity,
    ObservationMetricRecord,
)
from backend.app.domain.imports import CowObservation
from backend.app.services.analysis_rules import severity_rank


def finding_recoverable_loss(finding: AnalysisFindingRecord) -> float:
    evidence_loss = finding.evidence_json.get("recoverable_loss_estimate")
    if isinstance(evidence_loss, int | float):
        return float(evidence_loss)
    if finding.economic_impact_estimate is not None:
        return float(finding.economic_impact_estimate)
    return 0.0


class CowAttentionRankingStrategy:
    def score(
        self,
        observation: CowObservation,
        metric: ObservationMetricRecord | None,
        findings: Sequence[AnalysisFindingRecord],
    ) -> float:
        if not findings:
            return 0.0
        recoverable_loss = metric.recoverable_loss_estimate if metric and metric.recoverable_loss_estimate else 0.0
        milk_loss_pct = metric.milk_loss_pct if metric and metric.milk_loss_pct else 0.0
        duration_penalty = max(
            (
                18.0
                if finding.pattern == AlertPattern.chronic
                else 12.0
                if finding.pattern == AlertPattern.repeated
                else 8.0
                if finding.pattern == AlertPattern.worsening
                else 0.0
            )
            for finding in findings
        )
        health_evidence = 18.0 if any(finding.rule_id == "scc_risk" for finding in findings) else 0.0
        component_penalty = 8.0 if any(finding.rule_id == "low_protein" for finding in findings) else 0.0
        trend_decline = 10.0 if any(finding.rule_id == "positive_margin_decline" for finding in findings) else 0.0
        repeated_alert = 10.0 if any(
            finding.pattern in {AlertPattern.repeated, AlertPattern.chronic} for finding in findings
        ) else 0.0
        confidence_penalty = {
            "high": 0.0,
            "medium": -4.0,
            "low": -12.0,
        }.get(metric.confidence_level if metric else "low", -12.0)
        latest_risk = max(finding.risk_score or 0 for finding in findings)
        dry_penalty = -25.0 if observation.dry else 0.0
        return round(
            max(
                0.0,
                min(
                    100.0,
                    latest_risk * 0.35
                    + recoverable_loss * 6.0
                    + milk_loss_pct * 0.8
                    + duration_penalty
                    + health_evidence
                    + component_penalty
                    + trend_decline
                    + repeated_alert
                    + confidence_penalty
                    + dry_penalty,
                ),
            ),
            2,
        )

    @staticmethod
    def main_reason(findings: Sequence[AnalysisFindingRecord]) -> str | None:
        if not findings:
            return None
        lead = max(
            findings,
            key=lambda finding: (
                finding_recoverable_loss(finding),
                severity_rank(finding.severity),
                finding.risk_score or 0,
            ),
        )
        return lead.rule_id

    @staticmethod
    def suggested_action(rule_id: str | None) -> str | None:
        actions = {
            "low_margin": "Check feed cost, milk yield, and direct cow costs first.",
            "low_milk": "Check milk drop against DIM, ration, and recent cow history.",
            "positive_margin_decline": "Check why milk and margin are declining before the cow turns negative.",
            "scc_risk": "Inspect udder and milk, then review the recent SCC pattern.",
            "low_protein": "Review nutrition context and recent protein trend.",
            "data_quality": "Complete missing data before making a confident decision.",
        }
        return actions.get(rule_id or "")


class BottleneckSummarizer:
    def build_primary(self, findings: Sequence[AnalysisFindingRecord]) -> FarmBottleneckSummary | None:
        bottlenecks = self.build_all(findings)
        return bottlenecks[0] if bottlenecks else None

    def build_all(self, findings: Sequence[AnalysisFindingRecord]) -> list[FarmBottleneckSummary]:
        actionable_findings = [finding for finding in findings if finding.severity != FindingSeverity.monitor]
        if not actionable_findings:
            return []
        grouped: dict[str, list[AnalysisFindingRecord]] = defaultdict(list)
        for finding in actionable_findings:
            grouped[finding.rule_id].append(finding)

        summaries: list[FarmBottleneckSummary] = []
        for rule_id, items in sorted(grouped.items(), key=lambda pair: self._score(pair[1]), reverse=True):
            lead = max(items, key=lambda item: (severity_rank(item.severity), item.risk_score or 0))
            economic_impact = round(sum(finding_recoverable_loss(item) for item in items), 2)
            summaries.append(
                FarmBottleneckSummary(
                    rule_id=rule_id,
                    message_code=lead.message_code,
                    category=lead.category,
                    severity=lead.severity,
                    affected_cows=len({item.cow_id for item in items if item.cow_id}),
                    finding_count=len(items),
                    average_risk_score=round(sum(item.risk_score or 0 for item in items) / len(items), 2),
                    economic_impact_estimate=economic_impact,
                    evidence_json={
                        "top_patterns": sorted({item.pattern for item in items if item.pattern is not None}, key=str),
                        "example_cow_id": lead.cow_id,
                        "estimated_recoverable_loss": economic_impact,
                    },
                )
            )
        return summaries

    @staticmethod
    def _score(items: Sequence[AnalysisFindingRecord]) -> tuple[float, float]:
        average_risk = sum(item.risk_score or 0 for item in items) / len(items)
        economic_impact = sum(finding_recoverable_loss(item) for item in items)
        return (economic_impact * 10.0 + len(items) * 20.0 + average_risk, average_risk)
