from collections.abc import Sequence
from typing import Any, Protocol, TypeVar
from uuid import UUID

import httpx
from fastapi import Depends

from backend.app.core.config import Settings, get_settings
from backend.app.domain.analysis import AnalysisFindingRecord, ObservationMetricRecord
from backend.app.domain.imports import CowObservation
from backend.app.repositories.imports import InMemoryImportRepository
from backend.app.repositories.mappers import AnalysisMapper


DELETE_FILTER_BATCH_SIZE = 50
SELECT_PAGE_SIZE = 1000
UPSERT_BATCH_SIZE = 250
T = TypeVar("T")


def _chunked(items: Sequence[T], size: int) -> list[Sequence[T]]:
    return [items[offset : offset + size] for offset in range(0, len(items), size)]


class AnalysisRepository(Protocol):
    async def list_observations(self, farm_id: UUID, cow_id: str | None = None) -> list[CowObservation]:
        ...

    async def list_metrics(self, farm_id: UUID, cow_id: str | None = None) -> list[ObservationMetricRecord]:
        ...

    async def list_findings(self, farm_id: UUID, cow_id: str | None = None) -> list[AnalysisFindingRecord]:
        ...

    async def replace_metrics(self, farm_id: UUID, metrics: Sequence[ObservationMetricRecord]) -> list[ObservationMetricRecord]:
        ...

    async def replace_findings(self, farm_id: UUID, findings: Sequence[AnalysisFindingRecord]) -> list[AnalysisFindingRecord]:
        ...


class InMemoryAnalysisRepository:
    def __init__(self, import_repository: InMemoryImportRepository | None = None) -> None:
        self._import_repository = import_repository or InMemoryImportRepository()
        self.metrics: dict[UUID, ObservationMetricRecord] = {}
        self.findings: list[AnalysisFindingRecord] = []

    async def list_observations(self, farm_id: UUID, cow_id: str | None = None) -> list[CowObservation]:
        observations = [
            observation
            for observation in self._import_repository.observations.values()
            if observation.farm_id == farm_id and (cow_id is None or observation.cow_id == cow_id)
        ]
        return sorted(observations, key=lambda item: (item.cow_id, item.observation_date, item.days_in_milk, item.id))

    async def list_metrics(self, farm_id: UUID, cow_id: str | None = None) -> list[ObservationMetricRecord]:
        metrics = [
            metric
            for metric in self.metrics.values()
            if metric.farm_id == farm_id and (cow_id is None or metric.cow_id == cow_id)
        ]
        return sorted(metrics, key=lambda item: (item.cow_id, item.observation_date, item.cow_observation_id))

    async def list_findings(self, farm_id: UUID, cow_id: str | None = None) -> list[AnalysisFindingRecord]:
        findings = [
            finding
            for finding in self.findings
            if finding.farm_id == farm_id and (cow_id is None or finding.cow_id == cow_id)
        ]
        return sorted(findings, key=lambda item: item.created_at, reverse=True)

    async def replace_metrics(self, farm_id: UUID, metrics: Sequence[ObservationMetricRecord]) -> list[ObservationMetricRecord]:
        observation_ids_for_farm = {
            observation.id
            for observation in self._import_repository.observations.values()
            if observation.farm_id == farm_id
        }
        for observation_id in observation_ids_for_farm:
            self.metrics.pop(observation_id, None)
        for metric in metrics:
            self.metrics[metric.cow_observation_id] = metric
        return list(metrics)

    async def replace_findings(self, farm_id: UUID, findings: Sequence[AnalysisFindingRecord]) -> list[AnalysisFindingRecord]:
        next_ids = {finding.id for finding in findings}
        self.findings = [
            finding
            for finding in self.findings
            if finding.farm_id != farm_id or finding.id in next_ids
        ]
        self.findings = [finding for finding in self.findings if finding.id not in next_ids]
        self.findings.extend(findings)
        return list(findings)


class SupabaseAnalysisRepository:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        if not settings.supabase_url:
            raise RuntimeError("NEXT_PUBLIC_SUPABASE_URL is required for Supabase analysis persistence.")
        if not settings.supabase_secret_key:
            raise RuntimeError("SUPABASE_SECRET_KEY is required for Supabase analysis persistence.")

        self._rest_url = f"{settings.supabase_url.rstrip('/')}/rest/v1"
        self._transport = transport
        self._headers = {
            "apikey": settings.supabase_secret_key,
            "Content-Type": "application/json",
        }

    async def list_observations(self, farm_id: UUID, cow_id: str | None = None) -> list[CowObservation]:
        params = {
            "select": "*",
            "farm_id": f"eq.{farm_id}",
            "order": "cow_id.asc,observation_date.asc,days_in_milk.asc",
        }
        if cow_id is not None:
            params["cow_id"] = f"eq.{cow_id}"
        rows = await self._select_all("cow_observations", params=params)
        return [AnalysisMapper.observation_from_row(row) for row in rows]

    async def list_metrics(self, farm_id: UUID, cow_id: str | None = None) -> list[ObservationMetricRecord]:
        params = {
            "select": "*",
            "farm_id": f"eq.{farm_id}",
            "order": "cow_id.asc,observation_date.asc",
        }
        if cow_id is not None:
            params["cow_id"] = f"eq.{cow_id}"
        rows = await self._select_all("cow_observation_metrics", params=params)
        return [AnalysisMapper.metric_from_row(row) for row in rows]

    async def list_findings(self, farm_id: UUID, cow_id: str | None = None) -> list[AnalysisFindingRecord]:
        params = {"select": "*", "farm_id": f"eq.{farm_id}", "order": "created_at.desc"}
        if cow_id is not None:
            params["cow_id"] = f"eq.{cow_id}"
        rows = await self._select_all("analysis_findings", params=params)
        return [AnalysisMapper.finding_from_row(row) for row in rows]

    async def replace_metrics(self, farm_id: UUID, metrics: Sequence[ObservationMetricRecord]) -> list[ObservationMetricRecord]:
        if not metrics:
            await self._request("DELETE", "cow_observation_metrics", params={"farm_id": f"eq.{farm_id}"})
            return []
        rows: list[dict[str, Any]] = []
        for batch in _chunked(metrics, UPSERT_BATCH_SIZE):
            rows.extend(
                await self._request(
                    "POST",
                    "cow_observation_metrics",
                    params={"select": "*", "on_conflict": "cow_observation_id"},
                    json=[AnalysisMapper.metric_to_row(metric) for metric in batch],
                    headers={"Prefer": "return=representation,resolution=merge-duplicates"},
                )
            )
        return [AnalysisMapper.metric_from_row(row) for row in rows]

    async def replace_findings(self, farm_id: UUID, findings: Sequence[AnalysisFindingRecord]) -> list[AnalysisFindingRecord]:
        if not findings:
            await self._request("DELETE", "analysis_findings", params={"farm_id": f"eq.{farm_id}"})
            return []
        existing_findings = await self.list_findings(farm_id)
        next_ids = {finding.id for finding in findings}
        stale_ids = [finding.id for finding in existing_findings if finding.id not in next_ids]
        rows: list[dict[str, Any]] = []
        for batch in _chunked(findings, UPSERT_BATCH_SIZE):
            rows.extend(
                await self._request(
                    "POST",
                    "analysis_findings",
                    params={"select": "*", "on_conflict": "id"},
                    json=[AnalysisMapper.finding_to_row(finding) for finding in batch],
                    headers={"Prefer": "return=representation,resolution=merge-duplicates"},
                )
            )
        for offset in range(0, len(stale_ids), DELETE_FILTER_BATCH_SIZE):
            batch = stale_ids[offset : offset + DELETE_FILTER_BATCH_SIZE]
            stale_filter = ",".join(str(finding_id) for finding_id in batch)
            await self._request(
                "DELETE",
                "analysis_findings",
                params={"farm_id": f"eq.{farm_id}", "id": f"in.({stale_filter})"},
            )
        return [AnalysisMapper.finding_from_row(row) for row in rows]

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
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(
                f"Supabase analysis request failed: {method} {table} "
                f"status={response.status_code} body={response.text}"
            ) from exc
        if method == "DELETE" and not response.content:
            return []
        data = response.json()
        if not isinstance(data, list):
            raise RuntimeError(f"Unexpected Supabase response from {table}.")
        return data

    async def _select_all(self, table: str, *, params: dict[str, str]) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        offset = 0
        while True:
            page = await self._request(
                "GET",
                table,
                params={
                    **params,
                    "limit": str(SELECT_PAGE_SIZE),
                    "offset": str(offset),
                },
            )
            rows.extend(page)
            if len(page) < SELECT_PAGE_SIZE:
                return rows
            offset += SELECT_PAGE_SIZE


def get_analysis_repository(settings: Settings = Depends(get_settings)) -> AnalysisRepository:
    return SupabaseAnalysisRepository(settings)
