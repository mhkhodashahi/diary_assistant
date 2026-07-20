import asyncio
import json
from typing import Any
from uuid import UUID

import httpx

from backend.app.core.config import Settings
from backend.app.domain.settings import FarmRuleSettingsUpdate, FarmSettingsUpdate
from backend.app.repositories.settings import SupabaseSettingsRepository


def test_supabase_settings_repository_persists_settings_and_rules() -> None:
    farm_id = "11111111-1111-1111-1111-111111111111"
    requests: list[httpx.Request] = []
    farm_settings_row: dict[str, Any] | None = None
    rule_settings_row: dict[str, Any] | None = None

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal farm_settings_row, rule_settings_row
        requests.append(request)
        assert request.headers["apikey"] == "sb_secret_test_key"
        assert "authorization" not in request.headers

        if request.method == "GET" and request.url.path == "/rest/v1/farm_settings":
            return httpx.Response(200, json=[farm_settings_row] if farm_settings_row else [], request=request)
        if request.method == "POST" and request.url.path == "/rest/v1/farm_settings":
            payload = json.loads(request.content)
            farm_settings_row = {
                **payload,
                "created_at": "2026-06-19T16:00:00+00:00",
                "updated_at": "2026-06-19T16:00:00+00:00",
            }
            return httpx.Response(201, json=[farm_settings_row], request=request)
        if request.method == "PATCH" and request.url.path == "/rest/v1/farm_settings":
            payload = json.loads(request.content)
            farm_settings_row = {
                **(farm_settings_row or {}),
                **payload,
                "created_at": "2026-06-19T16:00:00+00:00",
                "updated_at": "2026-06-19T17:00:00+00:00",
            }
            return httpx.Response(200, json=[farm_settings_row], request=request)

        if request.method == "GET" and request.url.path == "/rest/v1/farm_rule_settings":
            return httpx.Response(200, json=[rule_settings_row] if rule_settings_row else [], request=request)
        if request.method == "POST" and request.url.path == "/rest/v1/farm_rule_settings":
            payload = json.loads(request.content)
            rule_settings_row = {
                **payload,
                "created_at": "2026-06-19T16:00:00+00:00",
                "updated_at": "2026-06-19T16:00:00+00:00",
            }
            return httpx.Response(201, json=[rule_settings_row], request=request)
        if request.method == "PATCH" and request.url.path == "/rest/v1/farm_rule_settings":
            payload = json.loads(request.content)
            rule_settings_row = {
                **(rule_settings_row or {}),
                **payload,
                "created_at": "2026-06-19T16:00:00+00:00",
                "updated_at": "2026-06-19T17:00:00+00:00",
            }
            return httpx.Response(200, json=[rule_settings_row], request=request)

        return httpx.Response(404, json={"message": "not found"}, request=request)

    async def run_flow() -> None:
        repository = SupabaseSettingsRepository(
            Settings(
                NEXT_PUBLIC_SUPABASE_URL="https://example.supabase.co",
                NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY="publishable-key",
                SUPABASE_SECRET_KEY="sb_secret_test_key",
            ),
            transport=httpx.MockTransport(handler),
        )

        defaults = await repository.get_farm_settings(UUID(farm_id))
        assert defaults.farm_id == UUID(farm_id)
        assert defaults.milk_price_per_kg == 0.47
        assert defaults.ration_group_costs_json["high_yield"] == 8.5

        saved_settings = await repository.update_farm_settings(
            UUID(farm_id),
            "owner-user",
            FarmSettingsUpdate(
                milk_price_per_kg=0.47,
                default_feed_cost_eur=6.2,
                default_medicine_cost_eur=0.5,
                default_vet_cost_eur=0.4,
                default_other_cost_eur=0.3,
                currency="EUR",
                ration_group_costs_json={
                    "high_yield": 8.5,
                    "mid_lactation": 7.2,
                    "late_lactation": 5.4,
                    "dry": 3.1,
                    "sick": 9.8,
                },
            ),
        )
        assert saved_settings.milk_price_per_kg == 0.47

        saved_rules = await repository.update_rule_settings(
            UUID(farm_id),
            "owner-user",
            FarmRuleSettingsUpdate(
                high_scc_threshold=450,
                very_high_scc_threshold=1200,
                severe_scc_threshold=5500,
                low_protein_threshold=3.15,
                good_protein_threshold=3.7,
                low_margin_threshold=-1.5,
                fat_protein_ratio_low_threshold=0.95,
                fat_protein_ratio_high_threshold=1.45,
                urea_low_threshold=140,
                urea_high_threshold=280,
                early_lactation_min_milk_kg=26,
                mid_lactation_min_milk_kg=23,
                late_lactation_min_milk_kg=16,
            ),
        )
        assert saved_rules.high_scc_threshold == 450

        fetched_rules = await repository.get_rule_settings(UUID(farm_id))
        assert fetched_rules.low_margin_threshold == -1.5

    asyncio.run(run_flow())
    assert [request.method for request in requests].count("POST") == 2
