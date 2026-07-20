from collections.abc import Sequence

from backend.app.domain.analysis import AlertPattern, FindingCategory, FindingSeverity
from backend.app.domain.imports import CowObservation
from backend.app.domain.settings import FarmRuleSettingsRead


def expected_milk_threshold(observation: CowObservation, rules: FarmRuleSettingsRead) -> float:
    if observation.lactation_stage == "early":
        return rules.early_lactation_min_milk_kg
    if observation.lactation_stage == "mid":
        return rules.mid_lactation_min_milk_kg
    return rules.late_lactation_min_milk_kg


def classify_pattern(
    recent_active_states: Sequence[bool],
    *,
    current_active: bool,
    previous_active: bool,
    worsening: bool = False,
    improving: bool = False,
) -> AlertPattern:
    if current_active:
        recent_active_count = sum(1 for state in recent_active_states if state)
        if recent_active_count >= 3:
            return AlertPattern.chronic
        if recent_active_count >= 2:
            return AlertPattern.repeated
        if improving:
            return AlertPattern.improving
        if worsening:
            return AlertPattern.worsening
        if len(recent_active_states) >= 4 and len(set(recent_active_states[-4:])) > 1:
            transitions = sum(
                1
                for left, right in zip(recent_active_states[-4:], recent_active_states[-3:])
                if left != right
            )
            if transitions >= 2:
                return AlertPattern.fluctuating
        return AlertPattern.new

    if previous_active:
        return AlertPattern.recovered
    return AlertPattern.new


def severity_rank(severity: FindingSeverity) -> int:
    return {
        FindingSeverity.monitor: 1,
        FindingSeverity.review: 2,
        FindingSeverity.urgent: 3,
    }[severity]


def default_actionability(category: FindingCategory, severity: FindingSeverity) -> float:
    by_severity = {
        FindingSeverity.monitor: 35.0,
        FindingSeverity.review: 65.0,
        FindingSeverity.urgent: 90.0,
    }
    score = by_severity[severity]
    if category in {FindingCategory.milk_quality_risk, FindingCategory.economic_risk}:
        score += 5.0
    return min(score, 100.0)
