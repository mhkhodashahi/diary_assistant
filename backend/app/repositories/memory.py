from datetime import datetime, timezone
from typing import Any, Protocol
from uuid import UUID

import httpx
from fastapi import Depends

from backend.app.core.config import Settings, get_settings
from backend.app.domain.memory import FarmMemoryItemRecord, FarmMemoryStatus
from backend.app.repositories.mappers import MemoryMapper


class FarmMemoryRepository(Protocol):
    async def list_memory_items(
        self,
        farm_id: UUID,
        *,
        status: FarmMemoryStatus = FarmMemoryStatus.active,
        limit: int = 10,
    ) -> list[FarmMemoryItemRecord]:
        ...

    async def upsert_memory_item(self, item: FarmMemoryItemRecord) -> FarmMemoryItemRecord:
        ...


class InMemoryFarmMemoryRepository:
    def __init__(self) -> None:
        self.items: dict[tuple[UUID, str], FarmMemoryItemRecord] = {}

    async def list_memory_items(
        self,
        farm_id: UUID,
        *,
        status: FarmMemoryStatus = FarmMemoryStatus.active,
        limit: int = 10,
    ) -> list[FarmMemoryItemRecord]:
        items = [
            item
            for item in self.items.values()
            if item.farm_id == farm_id and item.status == status
        ]
        return sorted(items, key=lambda item: (item.importance, item.last_seen_at), reverse=True)[:limit]

    async def upsert_memory_item(self, item: FarmMemoryItemRecord) -> FarmMemoryItemRecord:
        key = (item.farm_id, item.stable_key)
        existing = self.items.get(key)
        if existing is None:
            self.items[key] = item
            return item
        updated = item.model_copy(
            update={
                "id": existing.id,
                "created_at": existing.created_at,
                "updated_at": datetime.now(timezone.utc),
            }
        )
        self.items[key] = updated
        return updated


class SupabaseFarmMemoryRepository:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        if not settings.supabase_url:
            raise RuntimeError("NEXT_PUBLIC_SUPABASE_URL is required for Supabase memory persistence.")
        if not settings.supabase_secret_key:
            raise RuntimeError("SUPABASE_SECRET_KEY is required for Supabase memory persistence.")

        self._rest_url = f"{settings.supabase_url.rstrip('/')}/rest/v1"
        self._transport = transport
        self._headers = {
            "apikey": settings.supabase_secret_key,
            "Content-Type": "application/json",
        }

    async def list_memory_items(
        self,
        farm_id: UUID,
        *,
        status: FarmMemoryStatus = FarmMemoryStatus.active,
        limit: int = 10,
    ) -> list[FarmMemoryItemRecord]:
        rows = await self._request(
            "GET",
            "farm_memory_items",
            params={
                "select": "*",
                "farm_id": f"eq.{farm_id}",
                "status": f"eq.{status.value}",
                "order": "importance.desc,last_seen_at.desc",
                "limit": str(limit),
            },
        )
        return [MemoryMapper.memory_item_from_row(row) for row in rows]

    async def upsert_memory_item(self, item: FarmMemoryItemRecord) -> FarmMemoryItemRecord:
        rows = await self._request(
            "POST",
            "farm_memory_items",
            params={"on_conflict": "farm_id,stable_key"},
            json=MemoryMapper.memory_item_to_row(item),
            headers={"Prefer": "resolution=merge-duplicates,return=representation"},
        )
        return MemoryMapper.memory_item_from_row(rows[0])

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


def get_farm_memory_repository(settings: Settings = Depends(get_settings)) -> FarmMemoryRepository:
    return SupabaseFarmMemoryRepository(settings)
