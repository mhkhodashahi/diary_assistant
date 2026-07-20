from typing import Any, Protocol
from uuid import UUID

import httpx
from fastapi import Depends

from backend.app.core.config import Settings, get_settings
from backend.app.domain.farms import Farm, FarmCreate, FarmMember, FarmMemberCreate, FarmRole


class FarmRepository(Protocol):
    async def create_farm(self, owner_user_id: str, owner_email: str | None, data: FarmCreate) -> Farm:
        ...

    async def list_farms_for_user(self, user_id: str) -> list[tuple[Farm, FarmRole]]:
        ...

    async def get_farm_for_user(self, farm_id: UUID, user_id: str) -> tuple[Farm, FarmRole] | None:
        ...

    async def list_members(self, farm_id: UUID, user_id: str) -> list[FarmMember] | None:
        ...

    async def add_member(self, farm_id: UUID, actor_user_id: str, data: FarmMemberCreate) -> FarmMember | None:
        ...


class InMemoryFarmRepository:
    def __init__(self) -> None:
        self._farms: dict[UUID, Farm] = {}
        self._members: dict[UUID, FarmMember] = {}

    async def create_farm(self, owner_user_id: str, owner_email: str | None, data: FarmCreate) -> Farm:
        farm = Farm(name=data.name)
        member = FarmMember(
            farm_id=farm.id,
            supabase_user_id=owner_user_id,
            email=owner_email,
            role=FarmRole.owner,
        )
        self._farms[farm.id] = farm
        self._members[member.id] = member
        return farm

    async def list_farms_for_user(self, user_id: str) -> list[tuple[Farm, FarmRole]]:
        result: list[tuple[Farm, FarmRole]] = []
        for member in self._members.values():
            if member.supabase_user_id == user_id and member.farm_id in self._farms:
                result.append((self._farms[member.farm_id], member.role))
        return result

    async def get_farm_for_user(self, farm_id: UUID, user_id: str) -> tuple[Farm, FarmRole] | None:
        for member in self._members.values():
            if member.farm_id == farm_id and member.supabase_user_id == user_id:
                farm = self._farms.get(farm_id)
                if farm:
                    return farm, member.role
        return None

    async def list_members(self, farm_id: UUID, user_id: str) -> list[FarmMember] | None:
        if await self.get_farm_for_user(farm_id, user_id) is None:
            return None
        return [member for member in self._members.values() if member.farm_id == farm_id]

    async def add_member(self, farm_id: UUID, actor_user_id: str, data: FarmMemberCreate) -> FarmMember | None:
        farm_with_role = await self.get_farm_for_user(farm_id, actor_user_id)
        if farm_with_role is None:
            return None
        _, role = farm_with_role
        if role != FarmRole.owner:
            return None

        for member in self._members.values():
            if member.farm_id == farm_id and member.supabase_user_id == data.supabase_user_id:
                return member

        member = FarmMember(
            farm_id=farm_id,
            supabase_user_id=data.supabase_user_id,
            email=data.email,
            role=data.role,
            language=data.language,
        )
        self._members[member.id] = member
        return member


class SupabaseFarmRepository:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        if not settings.supabase_url:
            raise RuntimeError("NEXT_PUBLIC_SUPABASE_URL is required for Supabase farm persistence.")
        if not settings.supabase_secret_key:
            raise RuntimeError("SUPABASE_SECRET_KEY is required for Supabase farm persistence.")

        self._rest_url = f"{settings.supabase_url.rstrip('/')}/rest/v1"
        self._transport = transport
        self._headers = {
            "apikey": settings.supabase_secret_key,
            "Content-Type": "application/json",
        }

    async def create_farm(self, owner_user_id: str, owner_email: str | None, data: FarmCreate) -> Farm:
        farm_row = await self._insert_one("farms", {"name": data.name})
        farm = self._farm_from_row(farm_row)

        await self._insert_one(
            "farm_members",
            {
                "farm_id": str(farm.id),
                "supabase_user_id": owner_user_id,
                "email": owner_email,
                "role": FarmRole.owner.value,
                "language": "en",
            },
        )
        return farm

    async def list_farms_for_user(self, user_id: str) -> list[tuple[Farm, FarmRole]]:
        member_rows = await self._select(
            "farm_members",
            {
                "select": "farm_id,role",
                "supabase_user_id": f"eq.{user_id}",
                "order": "created_at.asc",
            },
        )
        if not member_rows:
            return []

        role_by_farm_id = {row["farm_id"]: FarmRole(row["role"]) for row in member_rows}
        farm_ids = ",".join(role_by_farm_id.keys())
        farm_rows = await self._select(
            "farms",
            {
                "select": "id,name,created_at",
                "id": f"in.({farm_ids})",
                "order": "created_at.asc",
            },
        )
        return [
            (self._farm_from_row(row), role_by_farm_id[row["id"]])
            for row in farm_rows
            if row["id"] in role_by_farm_id
        ]

    async def get_farm_for_user(self, farm_id: UUID, user_id: str) -> tuple[Farm, FarmRole] | None:
        member_row = await self._get_membership(farm_id, user_id)
        if member_row is None:
            return None

        farm_rows = await self._select(
            "farms",
            {
                "select": "id,name,created_at",
                "id": f"eq.{farm_id}",
                "limit": "1",
            },
        )
        if not farm_rows:
            return None
        return self._farm_from_row(farm_rows[0]), FarmRole(member_row["role"])

    async def list_members(self, farm_id: UUID, user_id: str) -> list[FarmMember] | None:
        if await self._get_membership(farm_id, user_id) is None:
            return None

        rows = await self._select(
            "farm_members",
            {
                "select": "id,farm_id,supabase_user_id,email,role,language,created_at",
                "farm_id": f"eq.{farm_id}",
                "order": "created_at.asc",
            },
        )
        return [self._member_from_row(row) for row in rows]

    async def add_member(self, farm_id: UUID, actor_user_id: str, data: FarmMemberCreate) -> FarmMember | None:
        actor_row = await self._get_membership(farm_id, actor_user_id)
        if actor_row is None or FarmRole(actor_row["role"]) != FarmRole.owner:
            return None

        existing_rows = await self._select(
            "farm_members",
            {
                "select": "id,farm_id,supabase_user_id,email,role,language,created_at",
                "farm_id": f"eq.{farm_id}",
                "supabase_user_id": f"eq.{data.supabase_user_id}",
                "limit": "1",
            },
        )
        if existing_rows:
            return self._member_from_row(existing_rows[0])

        row = await self._insert_one(
            "farm_members",
            {
                "farm_id": str(farm_id),
                "supabase_user_id": data.supabase_user_id,
                "email": data.email,
                "role": data.role.value,
                "language": data.language,
            },
        )
        return self._member_from_row(row)

    async def _get_membership(self, farm_id: UUID, user_id: str) -> dict[str, Any] | None:
        rows = await self._select(
            "farm_members",
            {
                "select": "id,farm_id,supabase_user_id,email,role,language,created_at",
                "farm_id": f"eq.{farm_id}",
                "supabase_user_id": f"eq.{user_id}",
                "limit": "1",
            },
        )
        return rows[0] if rows else None

    async def _select(self, table: str, params: dict[str, str]) -> list[dict[str, Any]]:
        return await self._request("GET", table, params=params)

    async def _insert_one(self, table: str, payload: dict[str, Any]) -> dict[str, Any]:
        rows = await self._request(
            "POST",
            table,
            json=payload,
            headers={"Prefer": "return=representation"},
        )
        if not rows:
            raise RuntimeError(f"Supabase insert into {table} returned no rows.")
        return rows[0]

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

    @staticmethod
    def _farm_from_row(row: dict[str, Any]) -> Farm:
        return Farm.model_validate(row)

    @staticmethod
    def _member_from_row(row: dict[str, Any]) -> FarmMember:
        return FarmMember.model_validate(row)


def get_farm_repository(settings: Settings = Depends(get_settings)) -> FarmRepository:
    return SupabaseFarmRepository(settings)
