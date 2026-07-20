from datetime import datetime, timezone
from typing import Any, Protocol
from uuid import UUID

import httpx
from fastapi import Depends

from backend.app.core.config import Settings, get_settings
from backend.app.domain.settings import (
    DEFAULT_RATION_GROUP_COSTS,
    FarmRuleSettingsRead,
    FarmRuleSettingsUpdate,
    FarmSettingsRead,
    FarmSettingsUpdate,
)


class SettingsRepository(Protocol):
    async def get_farm_settings(self, farm_id: UUID) -> FarmSettingsRead:
        ...

    async def update_farm_settings(
        self,
        farm_id: UUID,
        updated_by_user_id: str,
        data: FarmSettingsUpdate,
    ) -> FarmSettingsRead:
        ...

    async def get_rule_settings(self, farm_id: UUID) -> FarmRuleSettingsRead:
        ...

    async def update_rule_settings(
        self,
        farm_id: UUID,
        updated_by_user_id: str,
        data: FarmRuleSettingsUpdate,
    ) -> FarmRuleSettingsRead:
        ...


class InMemorySettingsRepository:
    def __init__(self) -> None:
        self._farm_settings: dict[UUID, FarmSettingsRead] = {}
        self._rule_settings: dict[UUID, FarmRuleSettingsRead] = {}

    async def get_farm_settings(self, farm_id: UUID) -> FarmSettingsRead:
        return self._farm_settings.get(farm_id, self._default_farm_settings(farm_id))

    async def update_farm_settings(
        self,
        farm_id: UUID,
        updated_by_user_id: str,
        data: FarmSettingsUpdate,
    ) -> FarmSettingsRead:
        existing = await self.get_farm_settings(farm_id)
        updated = existing.model_copy(
            update={
                **data.model_dump(),
                "updated_by_user_id": updated_by_user_id,
                "updated_at": datetime.now(timezone.utc),
            }
        )
        self._farm_settings[farm_id] = updated
        return updated

    async def get_rule_settings(self, farm_id: UUID) -> FarmRuleSettingsRead:
        return self._rule_settings.get(farm_id, self._default_rule_settings(farm_id))

    async def update_rule_settings(
        self,
        farm_id: UUID,
        updated_by_user_id: str,
        data: FarmRuleSettingsUpdate,
    ) -> FarmRuleSettingsRead:
        existing = await self.get_rule_settings(farm_id)
        updated = existing.model_copy(
            update={
                **data.model_dump(),
                "updated_by_user_id": updated_by_user_id,
                "updated_at": datetime.now(timezone.utc),
            }
        )
        self._rule_settings[farm_id] = updated
        return updated

    @staticmethod
    def _default_farm_settings(farm_id: UUID) -> FarmSettingsRead:
        return FarmSettingsRead(
            farm_id=farm_id,
            ration_group_costs_json=dict(DEFAULT_RATION_GROUP_COSTS),
        )

    @staticmethod
    def _default_rule_settings(farm_id: UUID) -> FarmRuleSettingsRead:
        return FarmRuleSettingsRead(farm_id=farm_id)


class SupabaseSettingsRepository:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        if not settings.supabase_url:
            raise RuntimeError("NEXT_PUBLIC_SUPABASE_URL is required for Supabase settings persistence.")
        if not settings.supabase_secret_key:
            raise RuntimeError("SUPABASE_SECRET_KEY is required for Supabase settings persistence.")

        self._rest_url = f"{settings.supabase_url.rstrip('/')}/rest/v1"
        self._transport = transport
        self._headers = {
            "apikey": settings.supabase_secret_key,
            "Content-Type": "application/json",
        }

    async def get_farm_settings(self, farm_id: UUID) -> FarmSettingsRead:
        rows = await self._select(
            "farm_settings",
            {
                "select": "*",
                "farm_id": f"eq.{farm_id}",
                "limit": "1",
            },
        )
        return (
            FarmSettingsRead.model_validate(rows[0])
            if rows
            else FarmSettingsRead(farm_id=farm_id, ration_group_costs_json=dict(DEFAULT_RATION_GROUP_COSTS))
        )

    async def update_farm_settings(
        self,
        farm_id: UUID,
        updated_by_user_id: str,
        data: FarmSettingsUpdate,
    ) -> FarmSettingsRead:
        rows = await self._select(
            "farm_settings",
            {"select": "farm_id", "farm_id": f"eq.{farm_id}", "limit": "1"},
        )
        payload = {
            "farm_id": str(farm_id),
            **data.model_dump(mode="json"),
            "updated_by_user_id": updated_by_user_id,
        }
        if rows:
            response_rows = await self._request(
                "PATCH",
                "farm_settings",
                params={"farm_id": f"eq.{farm_id}", "select": "*"},
                json=payload,
                headers={"Prefer": "return=representation"},
            )
        else:
            response_rows = await self._request(
                "POST",
                "farm_settings",
                json=payload,
                headers={"Prefer": "return=representation"},
            )
        return FarmSettingsRead.model_validate(response_rows[0])

    async def get_rule_settings(self, farm_id: UUID) -> FarmRuleSettingsRead:
        rows = await self._select(
            "farm_rule_settings",
            {
                "select": "*",
                "farm_id": f"eq.{farm_id}",
                "limit": "1",
            },
        )
        return FarmRuleSettingsRead.model_validate(rows[0]) if rows else FarmRuleSettingsRead(farm_id=farm_id)

    async def update_rule_settings(
        self,
        farm_id: UUID,
        updated_by_user_id: str,
        data: FarmRuleSettingsUpdate,
    ) -> FarmRuleSettingsRead:
        rows = await self._select(
            "farm_rule_settings",
            {"select": "farm_id", "farm_id": f"eq.{farm_id}", "limit": "1"},
        )
        payload = {
            "farm_id": str(farm_id),
            **data.model_dump(mode="json"),
            "updated_by_user_id": updated_by_user_id,
        }
        if rows:
            response_rows = await self._request(
                "PATCH",
                "farm_rule_settings",
                params={"farm_id": f"eq.{farm_id}", "select": "*"},
                json=payload,
                headers={"Prefer": "return=representation"},
            )
        else:
            response_rows = await self._request(
                "POST",
                "farm_rule_settings",
                json=payload,
                headers={"Prefer": "return=representation"},
            )
        return FarmRuleSettingsRead.model_validate(response_rows[0])

    async def _select(self, table: str, params: dict[str, str]) -> list[dict[str, Any]]:
        return await self._request("GET", table, params=params)

    async def _request(
        self,
        method: str,
        table: str,
        *,
        params: dict[str, str] | None = None,
        json: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> list[dict[str, Any]]:
        request_headers = {**self._headers, **(headers or {})}
        async with httpx.AsyncClient(timeout=10, transport=self._transport) as client:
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


def get_settings_repository(settings: Settings = Depends(get_settings)) -> SettingsRepository:
    return SupabaseSettingsRepository(settings)
