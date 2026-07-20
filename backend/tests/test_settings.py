from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from backend.app.core.auth import CurrentUser, get_current_user
from backend.app.main import create_app
from backend.app.repositories.farms import InMemoryFarmRepository, get_farm_repository
from backend.app.repositories.settings import InMemorySettingsRepository, get_settings_repository


@pytest.fixture
def client() -> Iterator[TestClient]:
    app = create_app()
    farm_repository = InMemoryFarmRepository()
    settings_repository = InMemorySettingsRepository()
    current_user = CurrentUser(id="owner-user", email="owner@example.com", claims={})

    async def fake_user() -> CurrentUser:
        return current_user

    app.dependency_overrides[get_current_user] = fake_user
    app.dependency_overrides[get_farm_repository] = lambda: farm_repository
    app.dependency_overrides[get_settings_repository] = lambda: settings_repository

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


def test_owner_can_read_and_update_settings_and_preview_margin(client: TestClient) -> None:
    create_response = client.post("/api/farms", json={"name": "Hof Beispiel"})
    assert create_response.status_code == 201
    farm_id = create_response.json()["id"]

    initial_response = client.get(f"/api/farms/{farm_id}/settings")
    assert initial_response.status_code == 200
    assert initial_response.json()["milk_price_per_kg"] == 0.47
    assert initial_response.json()["default_feed_cost_eur"] == 6.2
    assert initial_response.json()["ration_group_costs_json"]["high_yield"] == 8.5

    update_response = client.put(
        f"/api/farms/{farm_id}/settings",
        json={
            "milk_price_per_kg": 0.47,
            "default_feed_cost_eur": 6.2,
            "default_medicine_cost_eur": 0.5,
            "default_vet_cost_eur": 0.4,
            "default_other_cost_eur": 0.3,
            "currency": "EUR",
            "ration_group_costs_json": {
                "high_yield": 8.5,
                "mid_lactation": 7.2,
                "late_lactation": 5.4,
                "dry": 3.1,
                "sick": 9.8,
            },
        },
    )
    assert update_response.status_code == 200
    assert update_response.json()["milk_price_per_kg"] == 0.47
    assert update_response.json()["ration_group_costs_json"]["mid_lactation"] == 7.2

    rules_response = client.put(
        f"/api/farms/{farm_id}/settings/rules",
        json={
            "high_scc_threshold": 450,
            "very_high_scc_threshold": 1200,
            "severe_scc_threshold": 5500,
            "low_protein_threshold": 3.15,
            "good_protein_threshold": 3.7,
            "low_margin_threshold": -1.5,
            "fat_protein_ratio_low_threshold": 0.95,
            "fat_protein_ratio_high_threshold": 1.45,
            "urea_low_threshold": 140,
            "urea_high_threshold": 280,
            "early_lactation_min_milk_kg": 26,
            "mid_lactation_min_milk_kg": 23,
            "late_lactation_min_milk_kg": 16,
        },
    )
    assert rules_response.status_code == 200
    assert rules_response.json()["high_scc_threshold"] == 450
    assert rules_response.json()["low_margin_threshold"] == -1.5

    margin_response = client.post(
        f"/api/farms/{farm_id}/settings/margin-preview",
        json={"milk_kg": 32.0, "ration_group": "mid_lactation"},
    )
    assert margin_response.status_code == 200
    payload = margin_response.json()
    assert payload["milk_revenue"] == 15.04
    assert payload["feed_cost_eur"] == 7.2
    assert payload["estimated_daily_margin"] == 6.64


def test_worker_cannot_update_settings() -> None:
    app = create_app()
    farm_repository = InMemoryFarmRepository()
    settings_repository = InMemorySettingsRepository()
    current_user = {"id": "owner-user", "email": "owner@example.com"}

    async def fake_user() -> CurrentUser:
        return CurrentUser(id=current_user["id"], email=current_user["email"], claims={})

    app.dependency_overrides[get_current_user] = fake_user
    app.dependency_overrides[get_farm_repository] = lambda: farm_repository
    app.dependency_overrides[get_settings_repository] = lambda: settings_repository

    with TestClient(app) as client:
        create_response = client.post("/api/farms", json={"name": "Hof Beispiel"})
        farm_id = create_response.json()["id"]
        add_member_response = client.post(
            f"/api/farms/{farm_id}/members",
            json={
                "supabase_user_id": "worker-user",
                "email": "worker@example.com",
                "role": "worker",
                "language": "en",
            },
        )
        assert add_member_response.status_code == 201

        current_user["id"] = "worker-user"
        current_user["email"] = "worker@example.com"

        read_response = client.get(f"/api/farms/{farm_id}/settings")
        assert read_response.status_code == 200

        update_response = client.put(
            f"/api/farms/{farm_id}/settings",
            json={
                "milk_price_per_kg": 0.5,
                "default_feed_cost_eur": 6,
                "default_medicine_cost_eur": 0,
                "default_vet_cost_eur": 0,
                "default_other_cost_eur": 0,
                "currency": "EUR",
                "ration_group_costs_json": {
                    "high_yield": 0,
                    "mid_lactation": 0,
                    "late_lactation": 0,
                    "dry": 0,
                    "sick": 0,
                },
            },
        )
        assert update_response.status_code == 403

    app.dependency_overrides.clear()
