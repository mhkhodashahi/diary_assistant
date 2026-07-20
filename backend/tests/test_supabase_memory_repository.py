import asyncio
import json
from typing import Any
from uuid import UUID

import httpx

from backend.app.core.config import Settings
from backend.app.domain.memory import (
    FarmDecisionReason,
    FarmDecisionType,
    FarmMemoryItemRecord,
    FarmMemoryOutcomeStatus,
    FarmMemoryScope,
    FarmMemorySourceType,
    FarmMemoryType,
)
from backend.app.repositories.memory import SupabaseFarmMemoryRepository


def test_supabase_memory_repository_upserts_and_lists_active_memory() -> None:
    farm_id = "11111111-1111-1111-1111-111111111111"
    memory_id = "77777777-7777-7777-7777-777777777777"
    requests: list[httpx.Request] = []
    stored: dict[str, Any] | None = None

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal stored
        requests.append(request)
        assert request.headers["apikey"] == "sb_secret_test_key"

        if request.method == "POST" and request.url.path == "/rest/v1/farm_memory_items":
            assert request.url.params["on_conflict"] == "farm_id,stable_key"
            assert request.headers["prefer"] == "resolution=merge-duplicates,return=representation"
            payload = json.loads(request.content)
            stored = {
                **payload,
                "id": memory_id,
                "created_at": "2026-07-02T06:00:00+00:00",
                "updated_at": "2026-07-02T06:00:00+00:00",
            }
            return httpx.Response(201, json=[stored], request=request)

        if request.method == "GET" and request.url.path == "/rest/v1/farm_memory_items":
            assert request.url.params["farm_id"] == f"eq.{farm_id}"
            assert request.url.params["status"] == "eq.active"
            assert request.url.params["order"] == "importance.desc,last_seen_at.desc"
            return httpx.Response(200, json=[stored] if stored else [], request=request)

        return httpx.Response(404, json={"message": "not found"}, request=request)

    async def run_flow() -> None:
        repository = SupabaseFarmMemoryRepository(
            Settings(
                NEXT_PUBLIC_SUPABASE_URL="https://example.supabase.co",
                NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY="publishable-key",
                SUPABASE_SECRET_KEY="sb_secret_test_key",
            ),
            transport=httpx.MockTransport(handler),
        )
        created = await repository.upsert_memory_item(
            FarmMemoryItemRecord(
                farm_id=UUID(farm_id),
                scope=FarmMemoryScope.cow,
                cow_id="test_60017",
                memory_type=FarmMemoryType.farmer_decision,
                title="Farmer decision: Udder-health alert",
                summary="Farmer dismissed task for cow test_60017: checked yesterday.",
                evidence_json={"note": "checked yesterday"},
                source_type=FarmMemorySourceType.task_event,
                stable_key="farmer_decision:test_60017:udder-health-alert",
                alert_type="scc_risk",
                decision_type=FarmDecisionType.dismissed,
                decision_reason=FarmDecisionReason.monitoring,
                outcome_status=FarmMemoryOutcomeStatus.unknown,
                pattern_key="cow:test_60017:alert:scc_risk",
                lactation_stage="mid",
                importance=80,
            )
        )
        assert str(created.id) == memory_id

        listed = await repository.list_memory_items(UUID(farm_id), limit=5)
        assert listed[0].cow_id == "test_60017"
        assert listed[0].summary == "Farmer dismissed task for cow test_60017: checked yesterday."
        assert listed[0].alert_type == "scc_risk"
        assert listed[0].decision_reason == FarmDecisionReason.monitoring
        assert listed[0].pattern_key == "cow:test_60017:alert:scc_risk"

    asyncio.run(run_flow())
    assert [request.method for request in requests] == ["POST", "GET"]
