import asyncio
import json
from typing import Any
from uuid import UUID

import httpx

from backend.app.core.config import Settings
from backend.app.domain.explanations import (
    AssistantBriefingRecord,
    AssistantCowSummaryRecord,
    ExplanationLanguage,
    ExplanationSource,
    FarmStatusLabel,
)
from backend.app.repositories.explanations import SupabaseExplanationRepository


def test_supabase_explanation_repository_persists_and_reads_latest_briefing() -> None:
    farm_id = "11111111-1111-1111-1111-111111111111"
    briefing_id = "55555555-5555-5555-5555-555555555555"
    requests: list[httpx.Request] = []
    stored: dict[str, Any] | None = None

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal stored
        requests.append(request)
        assert request.headers["apikey"] == "sb_secret_test_key"

        if request.method == "POST" and request.url.path == "/rest/v1/assistant_briefings":
            payload = json.loads(request.content)
            stored = {
                **payload,
                "id": briefing_id,
                "created_at": "2026-06-20T10:00:00+00:00",
            }
            return httpx.Response(201, json=[stored], request=request)

        if request.method == "GET" and request.url.path == "/rest/v1/assistant_briefings":
            return httpx.Response(200, json=[stored] if stored else [], request=request)

        return httpx.Response(404, json={"message": "not found"}, request=request)

    async def run_flow() -> None:
        repository = SupabaseExplanationRepository(
            Settings(
                NEXT_PUBLIC_SUPABASE_URL="https://example.supabase.co",
                NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY="publishable-key",
                SUPABASE_SECRET_KEY="sb_secret_test_key",
            ),
            transport=httpx.MockTransport(handler),
        )

        created = await repository.create_briefing(
            AssistantBriefingRecord(
                farm_id=UUID(farm_id),
                language=ExplanationLanguage.en,
                source=ExplanationSource.openai,
                text="The farm needs attention today.",
                status_label=FarmStatusLabel.needs_attention,
                main_bottleneck="scc_risk",
                next_action="Review urgent cows.",
                confidence_note="Medium confidence.",
                evidence_points=["3 urgent cows"],
                model="gpt-5.5",
                context_json={"summary": {"urgent_cows": 3}},
            )
        )
        assert str(created.id) == briefing_id

        latest = await repository.get_latest_briefing(UUID(farm_id), language=ExplanationLanguage.en)
        assert latest is not None
        assert latest.text == "The farm needs attention today."
        assert latest.evidence_points == ["3 urgent cows"]

    asyncio.run(run_flow())
    assert [request.method for request in requests] == ["POST", "GET"]


def test_supabase_explanation_repository_persists_and_reads_cow_summary_cache() -> None:
    farm_id = "11111111-1111-1111-1111-111111111111"
    summary_id = "66666666-6666-6666-6666-666666666666"
    requests: list[httpx.Request] = []
    stored: dict[str, Any] | None = None

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal stored
        requests.append(request)
        assert request.headers["apikey"] == "sb_secret_test_key"

        if request.method == "POST" and request.url.path == "/rest/v1/assistant_cow_summaries":
            payload = json.loads(request.content)
            stored = {
                **payload,
                "id": summary_id,
                "created_at": "2026-06-20T10:00:00+00:00",
            }
            return httpx.Response(201, json=[stored], request=request)

        if request.method == "GET" and request.url.path == "/rest/v1/assistant_cow_summaries":
            assert request.url.params["cow_id"] == "eq.test_105717"
            assert request.url.params["evidence_hash"] == "eq.hash-1"
            return httpx.Response(200, json=[stored] if stored else [], request=request)

        return httpx.Response(404, json={"message": "not found"}, request=request)

    async def run_flow() -> None:
        repository = SupabaseExplanationRepository(
            Settings(
                NEXT_PUBLIC_SUPABASE_URL="https://example.supabase.co",
                NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY="publishable-key",
                SUPABASE_SECRET_KEY="sb_secret_test_key",
            ),
            transport=httpx.MockTransport(handler),
        )

        created = await repository.create_cow_summary(
            AssistantCowSummaryRecord(
                farm_id=UUID(farm_id),
                cow_id="test_105717",
                language=ExplanationLanguage.en,
                source=ExplanationSource.openai,
                text="Four short sentences.",
                evidence_hash="hash-1",
                model="gpt-5.5",
                context_json={"cow_id": "test_105717"},
            )
        )
        assert str(created.id) == summary_id

        latest = await repository.get_cow_summary(
            UUID(farm_id),
            "test_105717",
            language=ExplanationLanguage.en,
            evidence_hash="hash-1",
        )
        assert latest is not None
        assert latest.text == "Four short sentences."

    asyncio.run(run_flow())
    assert [request.method for request in requests] == ["POST", "GET"]
