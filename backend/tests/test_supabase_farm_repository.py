import asyncio
import json
from typing import Any

import httpx

from backend.app.core.config import Settings
from backend.app.domain.farms import FarmCreate, FarmMemberCreate, FarmRole
from backend.app.repositories.farms import SupabaseFarmRepository


def test_supabase_repository_persists_farms_and_members() -> None:
    farm_id = "11111111-1111-1111-1111-111111111111"
    owner_member_id = "22222222-2222-2222-2222-222222222222"
    worker_member_id = "33333333-3333-3333-3333-333333333333"
    created_at = "2026-06-19T16:00:00+00:00"
    farms: list[dict[str, Any]] = []
    farm_members: list[dict[str, Any]] = []
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        assert request.headers["apikey"] == "sb_secret_test_key"
        assert "authorization" not in request.headers

        if request.method == "POST" and request.url.path == "/rest/v1/farms":
            payload = json.loads(request.content)
            row = {"id": farm_id, "name": payload["name"], "created_at": created_at}
            farms.append(row)
            return httpx.Response(201, json=[row], request=request)

        if request.method == "POST" and request.url.path == "/rest/v1/farm_members":
            payload = json.loads(request.content)
            row = {
                "id": worker_member_id if payload["role"] == "worker" else owner_member_id,
                "farm_id": payload["farm_id"],
                "supabase_user_id": payload["supabase_user_id"],
                "email": payload.get("email"),
                "role": payload["role"],
                "language": payload["language"],
                "created_at": created_at,
            }
            farm_members.append(row)
            return httpx.Response(201, json=[row], request=request)

        if request.method == "GET" and request.url.path == "/rest/v1/farm_members":
            rows = farm_members
            farm_filter = request.url.params.get("farm_id")
            user_filter = request.url.params.get("supabase_user_id")
            if farm_filter:
                rows = [row for row in rows if row["farm_id"] == farm_filter.removeprefix("eq.")]
            if user_filter:
                rows = [
                    row
                    for row in rows
                    if row["supabase_user_id"] == user_filter.removeprefix("eq.")
                ]
            return httpx.Response(200, json=rows, request=request)

        if request.method == "GET" and request.url.path == "/rest/v1/farms":
            rows = farms
            id_filter = request.url.params.get("id")
            if id_filter == f"eq.{farm_id}":
                rows = [row for row in rows if row["id"] == farm_id]
            elif id_filter == f"in.({farm_id})":
                rows = [row for row in rows if row["id"] == farm_id]
            return httpx.Response(200, json=rows, request=request)

        return httpx.Response(404, json={"message": "not found"}, request=request)

    async def run_flow() -> None:
        repository = SupabaseFarmRepository(
            Settings(
                NEXT_PUBLIC_SUPABASE_URL="https://example.supabase.co",
                NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY="publishable-key",
                SUPABASE_SECRET_KEY="sb_secret_test_key",
            ),
            transport=httpx.MockTransport(handler),
        )

        farm = await repository.create_farm(
            "owner-user",
            "owner@example.com",
            FarmCreate(name="Hof Beispiel"),
        )
        assert str(farm.id) == farm_id

        listed_farms = await repository.list_farms_for_user("owner-user")
        assert [(farm.name, role) for farm, role in listed_farms] == [
            ("Hof Beispiel", FarmRole.owner)
        ]

        member = await repository.add_member(
            farm.id,
            "owner-user",
            FarmMemberCreate(
                supabase_user_id="worker-user",
                email="worker@example.com",
                role=FarmRole.worker,
                language="de",
            ),
        )
        assert member is not None
        assert member.language == "de"

        members = await repository.list_members(farm.id, "owner-user")
        assert members is not None
        assert [member.supabase_user_id for member in members] == ["owner-user", "worker-user"]

    asyncio.run(run_flow())
    assert [request.method for request in requests].count("POST") == 3
