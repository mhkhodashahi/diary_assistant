from datetime import datetime, timezone
from typing import Any, Protocol
from uuid import UUID

import httpx
from fastapi import Depends

from backend.app.core.config import Settings, get_settings
from backend.app.domain.analysis import AnalysisFindingRecord
from backend.app.domain.tasks import AssistantTaskRecord, TaskEventRecord, TaskStatus
from backend.app.repositories.mappers import TaskMapper


class TaskRepository(Protocol):
    async def list_findings(self, farm_id: UUID) -> list[AnalysisFindingRecord]:
        ...

    async def list_tasks(self, farm_id: UUID, *, status: TaskStatus | None = None) -> list[AssistantTaskRecord]:
        ...

    async def create_task(self, task: AssistantTaskRecord) -> AssistantTaskRecord:
        ...

    async def update_task_status(
        self,
        farm_id: UUID,
        task_id: UUID,
        *,
        status: TaskStatus,
        farmer_decision: str | None = None,
    ) -> AssistantTaskRecord | None:
        ...

    async def create_task_event(self, event: TaskEventRecord) -> TaskEventRecord:
        ...

    async def get_task(self, farm_id: UUID, task_id: UUID) -> AssistantTaskRecord | None:
        ...

    async def save_task_explanation(self, farm_id: UUID, task_id: UUID, explanation: str) -> AssistantTaskRecord | None:
        ...


class InMemoryTaskRepository:
    def __init__(self) -> None:
        self.findings: list[AnalysisFindingRecord] = []
        self.tasks: dict[UUID, AssistantTaskRecord] = {}
        self.events: dict[UUID, TaskEventRecord] = {}

    async def list_findings(self, farm_id: UUID) -> list[AnalysisFindingRecord]:
        return [finding for finding in self.findings if finding.farm_id == farm_id]

    async def list_tasks(self, farm_id: UUID, *, status: TaskStatus | None = None) -> list[AssistantTaskRecord]:
        tasks = [task for task in self.tasks.values() if task.farm_id == farm_id]
        if status is not None:
            tasks = [task for task in tasks if task.status == status]
        return sorted(tasks, key=lambda item: (item.priority_score, item.created_at), reverse=True)

    async def create_task(self, task: AssistantTaskRecord) -> AssistantTaskRecord:
        if task.generated_task_key:
            for existing in self.tasks.values():
                if existing.farm_id == task.farm_id and existing.generated_task_key == task.generated_task_key:
                    return existing
        elif task.title_code:
            for existing in self.tasks.values():
                if existing.farm_id == task.farm_id and existing.title_code == task.title_code:
                    return existing
        self.tasks[task.id] = task
        return task

    async def update_task_status(
        self,
        farm_id: UUID,
        task_id: UUID,
        *,
        status: TaskStatus,
        farmer_decision: str | None = None,
    ) -> AssistantTaskRecord | None:
        task = self.tasks.get(task_id)
        if task is None or task.farm_id != farm_id:
            return None
        updated = task.model_copy(
            update={
                "status": status,
                "farmer_decision": farmer_decision,
                "updated_at": datetime.now(timezone.utc),
            }
        )
        self.tasks[task_id] = updated
        return updated

    async def create_task_event(self, event: TaskEventRecord) -> TaskEventRecord:
        self.events[event.id] = event
        return event

    async def get_task(self, farm_id: UUID, task_id: UUID) -> AssistantTaskRecord | None:
        task = self.tasks.get(task_id)
        return task if task and task.farm_id == farm_id else None

    async def save_task_explanation(self, farm_id: UUID, task_id: UUID, explanation: str) -> AssistantTaskRecord | None:
        task = self.tasks.get(task_id)
        if task is None or task.farm_id != farm_id:
            return None
        updated = task.model_copy(
            update={
                "expanded_explanation": explanation,
                "updated_at": datetime.now(timezone.utc),
            }
        )
        self.tasks[task_id] = updated
        return updated


class SupabaseTaskRepository:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        if not settings.supabase_url:
            raise RuntimeError("NEXT_PUBLIC_SUPABASE_URL is required for Supabase task persistence.")
        if not settings.supabase_secret_key:
            raise RuntimeError("SUPABASE_SECRET_KEY is required for Supabase task persistence.")

        self._rest_url = f"{settings.supabase_url.rstrip('/')}/rest/v1"
        self._transport = transport
        self._headers = {
            "apikey": settings.supabase_secret_key,
            "Content-Type": "application/json",
        }

    async def list_findings(self, farm_id: UUID) -> list[AnalysisFindingRecord]:
        rows = await self._request(
            "GET",
            "analysis_findings",
            params={"select": "*", "farm_id": f"eq.{farm_id}", "order": "created_at.desc"},
        )
        return [TaskMapper.finding_from_row(row) for row in rows]

    async def list_tasks(self, farm_id: UUID, *, status: TaskStatus | None = None) -> list[AssistantTaskRecord]:
        params = {"select": "*", "farm_id": f"eq.{farm_id}", "order": "priority_score.desc,created_at.desc"}
        if status is not None:
            params["status"] = f"eq.{status.value}"
        rows = await self._request("GET", "assistant_tasks", params=params)
        return [TaskMapper.task_from_row(row) for row in rows]

    async def create_task(self, task: AssistantTaskRecord) -> AssistantTaskRecord:
        if task.generated_task_key:
            try:
                rows = await self._request(
                    "POST",
                    "assistant_tasks",
                    json=TaskMapper.task_to_row(task),
                    headers={"Prefer": "return=representation"},
                )
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code != 409:
                    raise
                existing = await self._get_task_by_generated_key(task.farm_id, task.generated_task_key)
                if existing is None:
                    raise
                return existing
            return TaskMapper.task_from_row(rows[0])

        try:
            rows = await self._request(
                "POST",
                "assistant_tasks",
                json=TaskMapper.task_to_row(task),
                headers={"Prefer": "return=representation"},
            )
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code != 409 or not task.title_code:
                raise
            existing = await self._get_task_by_title_code(task.farm_id, task.title_code)
            if existing is None:
                raise
            return existing
        return TaskMapper.task_from_row(rows[0])

    async def _get_task_by_generated_key(self, farm_id: UUID, generated_task_key: str) -> AssistantTaskRecord | None:
        rows = await self._request(
            "GET",
            "assistant_tasks",
            params={
                "select": "*",
                "farm_id": f"eq.{farm_id}",
                "generated_task_key": f"eq.{generated_task_key}",
                "limit": "1",
            },
        )
        return TaskMapper.task_from_row(rows[0]) if rows else None

    async def _get_task_by_title_code(self, farm_id: UUID, title_code: str) -> AssistantTaskRecord | None:
        rows = await self._request(
            "GET",
            "assistant_tasks",
            params={"select": "*", "farm_id": f"eq.{farm_id}", "title_code": f"eq.{title_code}", "limit": "1"},
        )
        return TaskMapper.task_from_row(rows[0]) if rows else None

    async def update_task_status(
        self,
        farm_id: UUID,
        task_id: UUID,
        *,
        status: TaskStatus,
        farmer_decision: str | None = None,
    ) -> AssistantTaskRecord | None:
        rows = await self._request(
            "PATCH",
            "assistant_tasks",
            params={"id": f"eq.{task_id}", "farm_id": f"eq.{farm_id}", "select": "*"},
            json={
                "status": status.value,
                "farmer_decision": farmer_decision,
            },
            headers={"Prefer": "return=representation"},
        )
        return TaskMapper.task_from_row(rows[0]) if rows else None

    async def create_task_event(self, event: TaskEventRecord) -> TaskEventRecord:
        rows = await self._request(
            "POST",
            "task_events",
            json=TaskMapper.event_to_row(event),
            headers={"Prefer": "return=representation"},
        )
        return TaskMapper.event_from_row(rows[0])

    async def get_task(self, farm_id: UUID, task_id: UUID) -> AssistantTaskRecord | None:
        rows = await self._request(
            "GET",
            "assistant_tasks",
            params={"select": "*", "farm_id": f"eq.{farm_id}", "id": f"eq.{task_id}", "limit": "1"},
        )
        return TaskMapper.task_from_row(rows[0]) if rows else None

    async def save_task_explanation(self, farm_id: UUID, task_id: UUID, explanation: str) -> AssistantTaskRecord | None:
        rows = await self._request(
            "PATCH",
            "assistant_tasks",
            params={"id": f"eq.{task_id}", "farm_id": f"eq.{farm_id}", "select": "*"},
            json={"expanded_explanation": explanation},
            headers={"Prefer": "return=representation"},
        )
        return TaskMapper.task_from_row(rows[0]) if rows else None

    async def _request(
        self,
        method: str,
        table: str,
        *,
        params: dict[str, str] | None = None,
        json: Any = None,
        headers: dict[str, str] | None = None,
    ) -> list[dict[str, Any]]:
        request_headers = {**self._headers, **(headers or {})}
        async with httpx.AsyncClient(timeout=20, transport=self._transport) as client:
            response = await client.request(
                method,
                f"{self._rest_url}/{table}",
                params=params,
                json=json,
                headers=request_headers,
            )
        response.raise_for_status()
        if method == "DELETE" and not response.content:
            return []
        data = response.json()
        if not isinstance(data, list):
            raise RuntimeError(f"Unexpected Supabase response from {table}.")
        return data


def get_task_repository(settings: Settings = Depends(get_settings)) -> TaskRepository:
    return SupabaseTaskRepository(settings)
