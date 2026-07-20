from abc import ABC
from datetime import date, datetime, timezone
from uuid import UUID

from backend.app.domain.analysis import AnalysisFindingRecord, FindingSeverity
from backend.app.domain.tasks import AssistantTaskRecord, TaskScope, TaskStatus, TaskType


class FindingTaskRule(ABC):
    rule_id: str
    title: str
    recommended_action: str

    def matches(self, finding: AnalysisFindingRecord) -> bool:
        return finding.rule_id == self.rule_id

    def should_create_task(self, finding: AnalysisFindingRecord) -> bool:
        return finding.severity != FindingSeverity.monitor or finding.rule_id == "data_quality"

    def build_task(self, farm_id: UUID, finding: AnalysisFindingRecord) -> AssistantTaskRecord:
        key = self.task_key(finding)
        return AssistantTaskRecord(
            farm_id=farm_id,
            cow_id=finding.cow_id,
            created_for_date=self.created_for_date(finding),
            scope=TaskScope.cow if finding.cow_id else TaskScope.farm,
            priority=finding.severity.value,
            status=TaskStatus.open,
            title=self.title,
            title_code=key,
            generated_task_key=key,
            recommended_action=self.recommended_action,
            reason=finding.message_code,
            evidence=f"{finding.category.value} · {finding.pattern.value if finding.pattern else 'new'}",
            source_finding_id=finding.id,
            task_type=self.task_type(finding),
            priority_score=self.priority_score(finding),
            evidence_json=self.evidence_json(finding, key),
        )

    @staticmethod
    def task_key(finding: AnalysisFindingRecord) -> str:
        observation_date = str(finding.evidence_json.get("observation_date", ""))
        cow = finding.cow_id or "farm"
        return f"{finding.rule_id}:{cow}:{observation_date}"

    @staticmethod
    def created_for_date(finding: AnalysisFindingRecord) -> date:
        observation_date = finding.evidence_json.get("observation_date")
        return date.fromisoformat(str(observation_date)) if observation_date else datetime.now(timezone.utc).date()

    @staticmethod
    def task_type(finding: AnalysisFindingRecord) -> TaskType:
        if finding.rule_id == "data_quality":
            return TaskType.data_warning
        if finding.severity == FindingSeverity.urgent:
            return TaskType.urgent_action
        if finding.severity == FindingSeverity.review:
            return TaskType.review
        return TaskType.monitor

    @staticmethod
    def priority_score(finding: AnalysisFindingRecord) -> float:
        return round(
            (finding.risk_score or 0)
            + (finding.actionability_score or 0) * 0.2
            + float(finding.evidence_json.get("recoverable_loss_estimate") or 0) * 4
            + (10 if finding.severity == FindingSeverity.urgent else 0),
            2,
        )

    @staticmethod
    def evidence_json(finding: AnalysisFindingRecord, key: str) -> dict[str, object]:
        return {
            "task_key": key,
            "rule_id": finding.rule_id,
            "observation_date": finding.evidence_json.get("observation_date"),
            "pattern": finding.pattern.value if finding.pattern else None,
            "category": finding.category.value,
            "risk_score": finding.risk_score,
            "recoverable_loss_estimate": finding.evidence_json.get("recoverable_loss_estimate"),
            "estimated_daily_margin": finding.evidence_json.get("estimated_daily_margin"),
            "expected_milk_kg": finding.evidence_json.get("expected_milk_kg"),
            "milk_gap_kg": finding.evidence_json.get("milk_gap_kg"),
            "milk_loss_pct": finding.evidence_json.get("milk_loss_pct"),
            "confidence_level": finding.evidence_json.get("confidence_level"),
            "confidence_note": finding.evidence_json.get("confidence_note"),
            "finding_evidence": finding.evidence_json,
        }


class SccRiskTaskRule(FindingTaskRule):
    rule_id = "scc_risk"
    title = "Udder-health alert"
    recommended_action = "Inspect udder and milk, then review the recent SCC pattern."


class LowMilkTaskRule(FindingTaskRule):
    rule_id = "low_milk"
    title = "Milk yield review"
    recommended_action = "Review yield drop against lactation stage and recent trend."


class PositiveMarginDeclineTaskRule(FindingTaskRule):
    rule_id = "positive_margin_decline"
    title = "Declining performance review"
    recommended_action = "Check why milk and margin are declining before the cow turns negative."


class LowProteinTaskRule(FindingTaskRule):
    rule_id = "low_protein"
    title = "Protein review"
    recommended_action = "Review nutrition context and recent protein trend."


class LowMarginTaskRule(FindingTaskRule):
    rule_id = "low_margin"
    title = "Margin follow-up"
    recommended_action = "Review feed cost, yield, and short-term economic pressure."


class DataQualityTaskRule(FindingTaskRule):
    rule_id = "data_quality"
    title = "Data-quality warning"
    recommended_action = "Check missing fields before acting on this cow."


class DefaultFindingTaskRule(FindingTaskRule):
    rule_id = "*"
    title = "Farm review"
    recommended_action = "Review this finding."

    def matches(self, finding: AnalysisFindingRecord) -> bool:
        return True


class TaskRuleRegistry:
    def __init__(self, rules: list[FindingTaskRule] | None = None) -> None:
        self._rules = rules or [
            SccRiskTaskRule(),
            LowMilkTaskRule(),
            PositiveMarginDeclineTaskRule(),
            LowProteinTaskRule(),
            LowMarginTaskRule(),
            DataQualityTaskRule(),
            DefaultFindingTaskRule(),
        ]

    def for_finding(self, finding: AnalysisFindingRecord) -> FindingTaskRule:
        for rule in self._rules:
            if rule.matches(finding):
                return rule
        return DefaultFindingTaskRule()
