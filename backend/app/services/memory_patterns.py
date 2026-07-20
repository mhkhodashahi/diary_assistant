from datetime import datetime, timedelta, timezone

from backend.app.domain.memory import FarmMemoryItemRecord, FarmMemoryOutcomeStatus, FarmMemoryPatternMatch
from backend.app.domain.tasks import AssistantTaskRecord


class MemoryPatternService:
    same_cow_days = 90
    herd_alert_days = 30

    def match_tasks(
        self,
        tasks: list[AssistantTaskRecord],
        memory_items: list[FarmMemoryItemRecord],
        *,
        now: datetime | None = None,
        limit: int = 10,
    ) -> list[FarmMemoryPatternMatch]:
        reference_time = now or datetime.now(timezone.utc)
        matches: list[FarmMemoryPatternMatch] = []

        for task in tasks:
            if task.status.value != "open":
                continue
            alert_type = alert_type_from_task(task)
            same_cow = [
                item
                for item in memory_items
                if item.cow_id == task.cow_id
                and item.alert_type == alert_type
                and item.last_seen_at >= reference_time - timedelta(days=self.same_cow_days)
            ]
            herd_alert = [
                item
                for item in memory_items
                if item.alert_type == alert_type
                and item.cow_id != task.cow_id
                and item.last_seen_at >= reference_time - timedelta(days=self.herd_alert_days)
            ]
            if same_cow:
                matches.append(self._build_match(task, alert_type, "same_cow_alert", same_cow, base_score=90))
            if herd_alert:
                matches.append(self._build_match(task, alert_type, "herd_alert_pattern", herd_alert, base_score=55))

        return sorted(matches, key=lambda item: item.score, reverse=True)[:limit]

    def _build_match(
        self,
        task: AssistantTaskRecord,
        alert_type: str,
        match_type: str,
        items: list[FarmMemoryItemRecord],
        *,
        base_score: float,
    ) -> FarmMemoryPatternMatch:
        ranked = sorted(items, key=lambda item: item.last_seen_at, reverse=True)
        latest = ranked[0]
        positive_outcomes = [
            item for item in ranked if item.outcome_status in {FarmMemoryOutcomeStatus.improved, FarmMemoryOutcomeStatus.resolved}
        ]
        reason_counts: dict[str, int] = {}
        for item in ranked:
            if item.decision_reason:
                reason_counts[item.decision_reason.value] = reason_counts.get(item.decision_reason.value, 0) + 1
        most_common_reason = max(reason_counts, key=reason_counts.get) if reason_counts else None
        score = base_score + min(len(ranked), 5) * 4 + len(positive_outcomes) * 3
        if latest.outcome_status in {FarmMemoryOutcomeStatus.improved, FarmMemoryOutcomeStatus.resolved}:
            score += 5

        subject = f"cow {task.cow_id}" if match_type == "same_cow_alert" and task.cow_id else "the herd"
        reason_text = f" Most common reason: {most_common_reason}." if most_common_reason else ""
        outcome_text = (
            f" {len(positive_outcomes)} had improved or resolved outcomes."
            if positive_outcomes
            else " No improved outcome has been confirmed yet."
        )
        return FarmMemoryPatternMatch(
            task_id=task.id,
            cow_id=task.cow_id,
            alert_type=alert_type,
            match_type=match_type,
            summary=f"{subject} has {len(ranked)} recent memory item(s) for {alert_type}.{reason_text}{outcome_text}",
            decision_reason=latest.decision_reason,
            outcome_status=latest.outcome_status,
            matched_memory_ids=[item.id for item in ranked],
            score=round(score, 2),
            evidence_json={
                "task_title": task.title,
                "task_id": str(task.id),
                "memory_count": len(ranked),
                "latest_memory_summary": latest.summary,
                "latest_seen_at": latest.last_seen_at.isoformat(),
                "positive_outcome_count": len(positive_outcomes),
                "reason_counts": reason_counts,
            },
        )


def alert_type_from_task(task: AssistantTaskRecord) -> str:
    rule_id = task.evidence_json.get("rule_id")
    if isinstance(rule_id, str) and rule_id:
        return rule_id
    task_key = task.evidence_json.get("task_key") or task.title_code
    if isinstance(task_key, str) and ":" in task_key:
        return task_key.split(":", 1)[0]
    return task.title.lower().replace(" ", "_")
