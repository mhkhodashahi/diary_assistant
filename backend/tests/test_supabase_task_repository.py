import asyncio
import json
from typing import Any
from uuid import UUID

import httpx

from backend.app.core.config import Settings
from backend.app.domain.tasks import AssistantTaskRecord, TaskEventRecord, TaskEventType, TaskScope, TaskStatus, TaskType
from backend.app.repositories.tasks import SupabaseTaskRepository


def test_supabase_task_repository_persists_tasks_and_events() -> None:
    farm_id = "11111111-1111-1111-1111-111111111111"
    finding_id = "22222222-2222-2222-2222-222222222222"
    task_id = "33333333-3333-3333-3333-333333333333"
    event_id = "44444444-4444-4444-4444-444444444444"
    requests: list[httpx.Request] = []
    tasks: dict[str, dict[str, Any]] = {}

    finding_row = {
        "id": finding_id,
        "farm_id": farm_id,
        "cow_id": "test_105717",
        "observation_id": None,
        "rule_id": "scc_risk",
        "message_code": "analysis.scc_risk",
        "category": "milk_quality_risk",
        "severity": "urgent",
        "pattern": "chronic",
        "risk_score": 91,
        "actionability_score": 95,
        "economic_impact_estimate": None,
        "evidence_json": {"observation_date": "2021-12-07"},
        "thresholds_json": {"very_high_scc_threshold": 1000},
        "created_at": "2026-06-20T09:00:00+00:00",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        assert request.headers["apikey"] == "sb_secret_test_key"

        if request.method == "GET" and request.url.path == "/rest/v1/analysis_findings":
            return httpx.Response(200, json=[finding_row], request=request)
        if request.method == "GET" and request.url.path == "/rest/v1/assistant_tasks":
            params = request.url.params
            if "id" in params:
                row = tasks.get(task_id)
                return httpx.Response(200, json=[row] if row else [], request=request)
            return httpx.Response(200, json=list(tasks.values()), request=request)
        if request.method == "POST" and request.url.path == "/rest/v1/assistant_tasks":
            payload = json.loads(request.content)
            row = {
                **payload,
                "id": task_id,
                "created_at": "2026-06-20T09:00:00+00:00",
                "updated_at": "2026-06-20T09:00:00+00:00",
            }
            tasks[task_id] = row
            return httpx.Response(201, json=[row], request=request)
        if request.method == "PATCH" and request.url.path == "/rest/v1/assistant_tasks":
            payload = json.loads(request.content)
            row = {**tasks[task_id], **payload, "updated_at": "2026-06-20T10:00:00+00:00"}
            tasks[task_id] = row
            return httpx.Response(200, json=[row], request=request)
        if request.method == "POST" and request.url.path == "/rest/v1/task_events":
            payload = json.loads(request.content)
            row = {**payload, "id": event_id, "created_at": "2026-06-20T10:00:00+00:00"}
            return httpx.Response(201, json=[row], request=request)

        return httpx.Response(404, json={"message": "not found"}, request=request)

    async def run_flow() -> None:
        repository = SupabaseTaskRepository(
            Settings(
                NEXT_PUBLIC_SUPABASE_URL="https://example.supabase.co",
                NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY="publishable-key",
                SUPABASE_SECRET_KEY="sb_secret_test_key",
            ),
            transport=httpx.MockTransport(handler),
        )

        findings = await repository.list_findings(UUID(farm_id))
        assert findings[0].rule_id == "scc_risk"

        task = await repository.create_task(
            AssistantTaskRecord(
                farm_id=UUID(farm_id),
                cow_id="test_105717",
                created_for_date="2021-12-07",
                scope=TaskScope.cow,
                priority="urgent",
                status=TaskStatus.open,
                title="Udder-health alert",
                title_code="scc_risk:test_105717:2021-12-07",
                generated_task_key="scc_risk:test_105717:2021-12-07",
                recommended_action="Inspect udder.",
                source_finding_id=UUID(finding_id),
                task_type=TaskType.urgent_action,
                priority_score=99,
                evidence_json={"task_key": "scc_risk:test_105717:2021-12-07"},
            )
        )
        assert str(task.id) == task_id

        updated = await repository.update_task_status(
            UUID(farm_id),
            UUID(task_id),
            status=TaskStatus.dismissed,
            farmer_decision="already checked",
        )
        assert updated is not None
        assert updated.status == TaskStatus.dismissed

        explained = await repository.save_task_explanation(
            UUID(farm_id),
            UUID(task_id),
            "Stored task explanation.",
        )
        assert explained is not None
        assert explained.expanded_explanation == "Stored task explanation."

        event = await repository.create_task_event(
            TaskEventRecord(
                farm_id=UUID(farm_id),
                task_id=UUID(task_id),
                actor_user_id="owner-user",
                event_type=TaskEventType.dismissed,
                from_status=TaskStatus.open,
                to_status=TaskStatus.dismissed,
                note="already checked",
            )
        )
        assert str(event.id) == event_id

        listed = await repository.list_tasks(UUID(farm_id))
        assert listed and listed[0].status == TaskStatus.dismissed

    asyncio.run(run_flow())
    assert [request.method for request in requests].count("POST") == 2
    assert [request.method for request in requests].count("PATCH") == 2


def test_supabase_task_repository_uses_generated_task_key_conflict_for_idempotency() -> None:
    farm_id = "11111111-1111-1111-1111-111111111111"
    task_id = "33333333-3333-3333-3333-333333333333"
    task_key = "scc_risk:test_105717:2021-12-07"
    requests: list[httpx.Request] = []

    existing_row = {
        "id": task_id,
        "farm_id": farm_id,
        "cow_id": "test_105717",
        "created_for_date": "2021-12-07",
        "scope": "cow",
        "priority": "urgent",
        "status": "dismissed",
        "title": "Udder-health alert",
        "title_code": task_key,
        "generated_task_key": task_key,
        "recommended_action": "Inspect udder.",
        "reason": None,
        "evidence": None,
        "farmer_decision": None,
        "source_finding_id": None,
        "task_type": "urgent_action",
        "priority_score": 99,
        "evidence_json": {"task_key": task_key},
        "expanded_explanation": None,
        "created_at": "2026-06-20T09:00:00+00:00",
        "updated_at": "2026-06-20T09:00:00+00:00",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        assert request.headers["apikey"] == "sb_secret_test_key"
        if request.method == "POST" and request.url.path == "/rest/v1/assistant_tasks":
            assert "on_conflict" not in request.url.params
            assert request.headers["prefer"] == "return=representation"
            return httpx.Response(409, json={"message": "duplicate key value violates unique constraint"}, request=request)
        if request.method == "GET" and request.url.path == "/rest/v1/assistant_tasks":
            assert request.url.params["generated_task_key"] == f"eq.{task_key}"
            return httpx.Response(200, json=[existing_row], request=request)
        return httpx.Response(404, json={"message": "not found"}, request=request)

    async def run_flow() -> None:
        repository = SupabaseTaskRepository(
            Settings(
                NEXT_PUBLIC_SUPABASE_URL="https://example.supabase.co",
                NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY="publishable-key",
                SUPABASE_SECRET_KEY="sb_secret_test_key",
            ),
            transport=httpx.MockTransport(handler),
        )
        task = await repository.create_task(
            AssistantTaskRecord(
                farm_id=UUID(farm_id),
                cow_id="test_105717",
                created_for_date="2021-12-07",
                scope=TaskScope.cow,
                priority="urgent",
                status=TaskStatus.open,
                title="Udder-health alert",
                title_code=task_key,
                generated_task_key=task_key,
                recommended_action="Inspect udder.",
                task_type=TaskType.urgent_action,
                priority_score=99,
                evidence_json={"task_key": task_key},
            )
        )
        assert str(task.id) == task_id
        assert task.status == TaskStatus.dismissed

    asyncio.run(run_flow())
    assert [request.method for request in requests] == ["POST", "GET"]
