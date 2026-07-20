from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from backend.app.core.auth import CurrentUser, get_current_user
from backend.app.main import create_app
from backend.app.repositories.farms import InMemoryFarmRepository, get_farm_repository


@pytest.fixture
def client() -> Iterator[TestClient]:
    app = create_app()
    repository = InMemoryFarmRepository()

    async def fake_user() -> CurrentUser:
        return CurrentUser(id="owner-user", email="owner@example.com", claims={})

    app.dependency_overrides[get_current_user] = fake_user
    app.dependency_overrides[get_farm_repository] = lambda: repository

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


def test_health_check(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_create_farm_and_add_member(client: TestClient) -> None:
    create_response = client.post("/api/farms", json={"name": "Hof Beispiel"})

    assert create_response.status_code == 201
    farm = create_response.json()
    assert farm["name"] == "Hof Beispiel"
    assert farm["current_user_role"] == "owner"

    list_response = client.get("/api/farms")
    assert list_response.status_code == 200
    assert len(list_response.json()) == 1

    member_response = client.post(
        f"/api/farms/{farm['id']}/members",
        json={
            "supabase_user_id": "worker-user",
            "email": "worker@example.com",
            "role": "worker",
            "language": "de",
        },
    )

    assert member_response.status_code == 201
    member = member_response.json()
    assert member["farm_id"] == farm["id"]
    assert member["role"] == "worker"
    assert member["language"] == "de"

    members_response = client.get(f"/api/farms/{farm['id']}/members")
    assert members_response.status_code == 200
    assert len(members_response.json()) == 2
