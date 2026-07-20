from typing import Any, Protocol
from uuid import UUID

import httpx
from fastapi import Depends

from backend.app.core.config import Settings, get_settings
from backend.app.domain.explanations import AssistantBriefingRecord, AssistantCowSummaryRecord, ExplanationLanguage
from backend.app.repositories.mappers import ExplanationMapper


class ExplanationRepository(Protocol):
    async def get_latest_briefing(
        self,
        farm_id: UUID,
        *,
        language: ExplanationLanguage | None = None,
    ) -> AssistantBriefingRecord | None:
        ...

    async def create_briefing(self, briefing: AssistantBriefingRecord) -> AssistantBriefingRecord:
        ...

    async def get_cow_summary(
        self,
        farm_id: UUID,
        cow_id: str,
        *,
        language: ExplanationLanguage,
        evidence_hash: str,
    ) -> AssistantCowSummaryRecord | None:
        ...

    async def create_cow_summary(self, summary: AssistantCowSummaryRecord) -> AssistantCowSummaryRecord:
        ...


class InMemoryExplanationRepository:
    def __init__(self) -> None:
        self.briefings: dict[UUID, AssistantBriefingRecord] = {}
        self.cow_summaries: dict[UUID, AssistantCowSummaryRecord] = {}

    async def get_latest_briefing(
        self,
        farm_id: UUID,
        *,
        language: ExplanationLanguage | None = None,
    ) -> AssistantBriefingRecord | None:
        rows = [
            briefing
            for briefing in self.briefings.values()
            if briefing.farm_id == farm_id and (language is None or briefing.language == language)
        ]
        return max(rows, key=lambda item: item.created_at) if rows else None

    async def create_briefing(self, briefing: AssistantBriefingRecord) -> AssistantBriefingRecord:
        self.briefings[briefing.id] = briefing
        return briefing

    async def get_cow_summary(
        self,
        farm_id: UUID,
        cow_id: str,
        *,
        language: ExplanationLanguage,
        evidence_hash: str,
    ) -> AssistantCowSummaryRecord | None:
        rows = [
            summary
            for summary in self.cow_summaries.values()
            if summary.farm_id == farm_id
            and summary.cow_id == cow_id
            and summary.language == language
            and summary.evidence_hash == evidence_hash
        ]
        return max(rows, key=lambda item: item.created_at) if rows else None

    async def create_cow_summary(self, summary: AssistantCowSummaryRecord) -> AssistantCowSummaryRecord:
        self.cow_summaries[summary.id] = summary
        return summary


class SupabaseExplanationRepository:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        if not settings.supabase_url:
            raise RuntimeError("NEXT_PUBLIC_SUPABASE_URL is required for Supabase explanation persistence.")
        if not settings.supabase_secret_key:
            raise RuntimeError("SUPABASE_SECRET_KEY is required for Supabase explanation persistence.")

        self._rest_url = f"{settings.supabase_url.rstrip('/')}/rest/v1"
        self._transport = transport
        self._headers = {
            "apikey": settings.supabase_secret_key,
            "Content-Type": "application/json",
        }

    async def get_latest_briefing(
        self,
        farm_id: UUID,
        *,
        language: ExplanationLanguage | None = None,
    ) -> AssistantBriefingRecord | None:
        params = {
            "select": "*",
            "farm_id": f"eq.{farm_id}",
            "order": "created_at.desc",
            "limit": "1",
        }
        if language is not None:
            params["language"] = f"eq.{language.value}"
        rows = await self._request("GET", "assistant_briefings", params=params)
        return ExplanationMapper.briefing_from_row(rows[0]) if rows else None

    async def create_briefing(self, briefing: AssistantBriefingRecord) -> AssistantBriefingRecord:
        rows = await self._request(
            "POST",
            "assistant_briefings",
            json=ExplanationMapper.briefing_to_row(briefing),
            headers={"Prefer": "return=representation"},
        )
        return ExplanationMapper.briefing_from_row(rows[0])

    async def get_cow_summary(
        self,
        farm_id: UUID,
        cow_id: str,
        *,
        language: ExplanationLanguage,
        evidence_hash: str,
    ) -> AssistantCowSummaryRecord | None:
        params = {
            "select": "*",
            "farm_id": f"eq.{farm_id}",
            "cow_id": f"eq.{cow_id}",
            "language": f"eq.{language.value}",
            "evidence_hash": f"eq.{evidence_hash}",
            "order": "created_at.desc",
            "limit": "1",
        }
        rows = await self._request("GET", "assistant_cow_summaries", params=params)
        return ExplanationMapper.cow_summary_from_row(rows[0]) if rows else None

    async def create_cow_summary(self, summary: AssistantCowSummaryRecord) -> AssistantCowSummaryRecord:
        rows = await self._request(
            "POST",
            "assistant_cow_summaries",
            json=ExplanationMapper.cow_summary_to_row(summary),
            headers={"Prefer": "return=representation"},
        )
        return ExplanationMapper.cow_summary_from_row(rows[0])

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
        data = response.json()
        if not isinstance(data, list):
            raise RuntimeError(f"Unexpected Supabase response from {table}.")
        return data


def get_explanation_repository(settings: Settings = Depends(get_settings)) -> ExplanationRepository:
    return SupabaseExplanationRepository(settings)
