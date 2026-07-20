from collections import defaultdict
from uuid import UUID

from backend.app.domain.analysis import AnalysisFindingRecord
from backend.app.domain.memory import (
    FarmDecisionReason,
    FarmDecisionType,
    FarmMemoryItemRecord,
    FarmMemoryOutcomeStatus,
    FarmMemoryScope,
    FarmMemorySourceType,
    FarmMemoryType,
)
from backend.app.domain.tasks import (
    AssistantTaskRecord,
    TaskEventRecord,
    TaskEventType,
    TaskStatus,
    TaskStatusUpdateResponse,
)
from backend.app.repositories.memory import FarmMemoryRepository
from backend.app.repositories.tasks import TaskRepository
from backend.app.services.memory_patterns import alert_type_from_task
from backend.app.services.task_rules import TaskRuleRegistry


class TaskService:
    def __init__(
        self,
        repository: TaskRepository,
        rule_registry: TaskRuleRegistry | None = None,
        memory_repository: FarmMemoryRepository | None = None,
    ):
        self._repository = repository
        self._rule_registry = rule_registry or TaskRuleRegistry()
        self._memory_repository = memory_repository

    async def generate_tasks(self, farm_id: UUID) -> list[AssistantTaskRecord]:
        findings = await self._repository.list_findings(farm_id)
        if not findings:
            return []

        current_tasks = await self._repository.list_tasks(farm_id)
        existing_by_key: dict[str, list[AssistantTaskRecord]] = defaultdict(list)
        existing_by_cow_title: dict[tuple[str, str], list[AssistantTaskRecord]] = defaultdict(list)
        for task in current_tasks:
            key = task.generated_task_key or str(task.evidence_json.get("task_key", task.title_code or ""))
            if key:
                existing_by_key[key].append(task)
            if task.cow_id and task.title:
                existing_by_cow_title[(task.cow_id, task.title)].append(task)

        created: list[AssistantTaskRecord] = []
        latest_finding_by_key: dict[str, AnalysisFindingRecord] = {}
        for finding in findings:
            rule = self._rule_registry.for_finding(finding)
            key = rule.task_key(finding)
            existing = latest_finding_by_key.get(key)
            if existing is None or (finding.risk_score or 0) > (existing.risk_score or 0):
                latest_finding_by_key[key] = finding

        for key, finding in latest_finding_by_key.items():
            rule = self._rule_registry.for_finding(finding)
            if not rule.should_create_task(finding):
                continue
            if existing_by_key.get(key):
                continue

            task = rule.build_task(farm_id, finding)
            stored = await self._repository.create_task(task)
            await self._remember_repeated_issue(stored, existing_by_cow_title.get((stored.cow_id or "", stored.title), []))
            await self._repository.create_task_event(
                TaskEventRecord(
                    farm_id=farm_id,
                    task_id=stored.id,
                    event_type=TaskEventType.created,
                    to_status=TaskStatus.open,
                )
            )
            created.append(stored)
        return created

    async def list_open_tasks(self, farm_id: UUID, limit: int = 5) -> list[AssistantTaskRecord]:
        tasks = await self._repository.list_tasks(farm_id, status=TaskStatus.open)
        return tasks[:limit]

    async def list_all_tasks(self, farm_id: UUID) -> list[AssistantTaskRecord]:
        return await self._repository.list_tasks(farm_id)

    async def update_status(
        self,
        farm_id: UUID,
        task_id: UUID,
        *,
        actor_user_id: str,
        status: TaskStatus,
        note: str | None = None,
        decision_reason: FarmDecisionReason | None = None,
        outcome_status: FarmMemoryOutcomeStatus | None = None,
    ) -> TaskStatusUpdateResponse | None:
        existing = await self._repository.get_task(farm_id, task_id)
        if existing is None:
            return None
        updated = await self._repository.update_task_status(
            farm_id,
            task_id,
            status=status,
            farmer_decision=note,
        )
        if updated is None:
            return None
        event_type = {
            TaskStatus.completed: TaskEventType.completed,
            TaskStatus.dismissed: TaskEventType.dismissed,
            TaskStatus.open: TaskEventType.reopened,
        }[status]
        event = await self._repository.create_task_event(
            TaskEventRecord(
                farm_id=farm_id,
                task_id=task_id,
                actor_user_id=actor_user_id,
                event_type=event_type,
                from_status=existing.status,
                to_status=status,
                note=note,
            )
        )
        await self._remember_farmer_decision(updated, event, status, note, decision_reason, outcome_status)
        return TaskStatusUpdateResponse(task=updated, event=event)

    async def _remember_farmer_decision(
        self,
        task: AssistantTaskRecord,
        event: TaskEventRecord,
        status: TaskStatus,
        note: str | None,
        decision_reason: FarmDecisionReason | None,
        outcome_status: FarmMemoryOutcomeStatus | None,
    ) -> None:
        if self._memory_repository is None:
            return

        note_text = note.strip() if note else ""
        if not note_text and decision_reason is None:
            return

        scope = FarmMemoryScope.cow if task.cow_id else FarmMemoryScope.farm
        subject = f"cow {task.cow_id}" if task.cow_id else "the farm"
        stable_subject = task.cow_id or "farm"
        stable_task = task.title.lower().replace(" ", "_")
        alert_type = alert_type_from_task(task)
        pattern_key = f"cow:{task.cow_id}:alert:{alert_type}" if task.cow_id else f"farm:alert:{alert_type}"
        outcome = outcome_status or default_outcome_status(status, decision_reason)
        reason_text = f" Reason: {decision_reason.value}." if decision_reason else ""
        note_suffix = f" Note: {note_text}" if note_text else ""
        await self._memory_repository.upsert_memory_item(
            FarmMemoryItemRecord(
                farm_id=task.farm_id,
                scope=scope,
                cow_id=task.cow_id,
                memory_type=FarmMemoryType.farmer_decision,
                title=f"Farmer decision: {task.title}",
                summary=f"Farmer {status.value} task '{task.title}' for {subject}.{reason_text}{note_suffix}",
                evidence_json={
                    "task_id": str(task.id),
                    "task_title": task.title,
                    "task_status": status.value,
                    "alert_type": alert_type,
                    "decision_reason": decision_reason.value if decision_reason else None,
                    "outcome_status": outcome.value,
                    "task_type": task.task_type.value,
                    "priority": task.priority,
                    "priority_score": task.priority_score,
                    "note": note_text,
                    "event_type": event.event_type.value,
                    "created_for_date": task.created_for_date.isoformat(),
                    "task_evidence": task.evidence_json,
                },
                source_type=FarmMemorySourceType.task_event,
                source_id=event.id,
                stable_key=f"farmer_decision:{stable_subject}:{stable_task}",
                alert_type=alert_type,
                decision_type=FarmDecisionType(status.value),
                decision_reason=decision_reason,
                outcome_status=outcome,
                pattern_key=pattern_key,
                lactation_stage=extract_lactation_stage(task),
                importance=85 if status == TaskStatus.completed else 75,
                last_seen_at=event.created_at,
            )
        )

    async def _remember_repeated_issue(
        self,
        task: AssistantTaskRecord,
        previous_tasks: list[AssistantTaskRecord],
    ) -> None:
        if self._memory_repository is None or not task.cow_id or not previous_tasks:
            return

        related = [previous for previous in previous_tasks if previous.id != task.id]
        if not related:
            return

        latest_evidence_date = str(task.evidence_json.get("observation_date", task.created_for_date.isoformat()))
        previous_ids = [str(previous.id) for previous in related]
        repeat_count = len(related) + 1
        alert_type = alert_type_from_task(task)
        await self._memory_repository.upsert_memory_item(
            FarmMemoryItemRecord(
                farm_id=task.farm_id,
                scope=FarmMemoryScope.cow,
                cow_id=task.cow_id,
                memory_type=FarmMemoryType.repeated_issue,
                title=f"Repeated issue: {task.title}",
                summary=(
                    f"Cow {task.cow_id} has repeated '{task.title}' tasks across {repeat_count} records. "
                    f"Latest evidence date: {latest_evidence_date}."
                ),
                evidence_json={
                    "cow_id": task.cow_id,
                    "alert_type": alert_type,
                    "task_id": str(task.id),
                    "previous_task_ids": previous_ids,
                    "repeat_count": repeat_count,
                    "latest_evidence_date": latest_evidence_date,
                    "task_title": task.title,
                    "task_type": task.task_type.value,
                    "priority": task.priority,
                    "priority_score": task.priority_score,
                    "task_evidence": task.evidence_json,
                },
                source_type=FarmMemorySourceType.task_history,
                source_id=task.id,
                stable_key=f"repeated_issue:{task.cow_id}:{task.title.lower().replace(' ', '_')}",
                alert_type=alert_type,
                decision_type=FarmDecisionType.repeated_issue,
                outcome_status=FarmMemoryOutcomeStatus.unknown,
                pattern_key=f"cow:{task.cow_id}:alert:{alert_type}",
                lactation_stage=extract_lactation_stage(task),
                importance=min(95, int(65 + (repeat_count * 5) + (task.priority_score / 10))),
                last_seen_at=task.created_at,
            )
        )


def default_outcome_status(
    status: TaskStatus,
    decision_reason: FarmDecisionReason | None,
) -> FarmMemoryOutcomeStatus:
    if decision_reason == FarmDecisionReason.resolved_on_own:
        return FarmMemoryOutcomeStatus.resolved
    if status == TaskStatus.open:
        return FarmMemoryOutcomeStatus.unknown
    return FarmMemoryOutcomeStatus.unknown


def extract_lactation_stage(task: AssistantTaskRecord) -> str | None:
    finding_evidence = task.evidence_json.get("finding_evidence")
    if isinstance(finding_evidence, dict):
        stage = finding_evidence.get("lactation_stage")
        return str(stage) if stage else None
    stage = task.evidence_json.get("lactation_stage")
    return str(stage) if stage else None
