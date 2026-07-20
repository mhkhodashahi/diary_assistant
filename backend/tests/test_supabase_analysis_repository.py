import asyncio
import json
from datetime import date
from typing import Any
from uuid import UUID

import httpx

from backend.app.core.config import Settings
from backend.app.domain.analysis import (
    AlertPattern,
    AnalysisFindingRecord,
    FindingCategory,
    FindingSeverity,
    ObservationMetricRecord,
)
from backend.app.repositories.analysis import UPSERT_BATCH_SIZE, SupabaseAnalysisRepository


def test_supabase_analysis_repository_reads_observations_and_replaces_outputs() -> None:
    farm_id = "11111111-1111-1111-1111-111111111111"
    observation_id = "55555555-5555-5555-5555-555555555555"
    stale_finding_id = "99999999-9999-9999-9999-999999999999"
    requests: list[httpx.Request] = []
    stored_metrics: list[dict[str, Any]] = []
    stored_findings: list[dict[str, Any]] = [
        {
            "id": stale_finding_id,
            "farm_id": farm_id,
            "cow_id": "test_105717",
            "observation_id": observation_id,
            "rule_id": "low_margin",
            "message_code": "analysis.low_margin",
            "category": "economic_risk",
            "severity": "review",
            "pattern": "new",
            "risk_score": 60,
            "actionability_score": 70,
            "economic_impact_estimate": 1.5,
            "evidence_json": {"observation_date": "2021-12-07"},
            "thresholds_json": {},
            "created_at": "2026-06-20T08:00:00+00:00",
        }
    ]

    observation_row = {
        "id": observation_id,
        "farm_id": farm_id,
        "import_batch_id": None,
        "import_file_id": None,
        "cow_id": "test_105717",
        "observation_date": "2021-12-07",
        "lactation_number": 7,
        "lactation_record_number": 17,
        "days_in_milk": 492,
        "milk_kg": 12.3,
        "ecm_kg": 13.5,
        "fat_pct": 4.55,
        "protein_pct": 3.95,
        "fat_protein_ratio": 1.15,
        "lactose_pct": 4.11,
        "somatic_cell_count": 1218,
        "urea": 228,
        "status": "0",
        "dry": False,
        "note": None,
        "source_type": "imported",
        "scc_unit": "thousand_cells_per_ml",
        "parity": 7,
        "lactation_stage": "late",
        "ration_group": None,
        "feed_cost_eur": None,
        "medicine_cost_eur": None,
        "vet_cost_eur": None,
        "other_cost_eur": None,
        "discarded_milk_kg": None,
        "withdrawal_until": None,
        "data_quality_flags": [],
        "source_file": "test_105717.csv",
        "source_record_key": "test_105717:2021-12-07:7:492",
        "created_at": "2026-06-20T09:00:00+00:00",
        "updated_at": "2026-06-20T09:00:00+00:00",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal stored_metrics, stored_findings
        requests.append(request)
        assert request.headers["apikey"] == "sb_secret_test_key"

        if request.method == "GET" and request.url.path == "/rest/v1/cow_observations":
            return httpx.Response(200, json=[observation_row], request=request)
        if request.method == "GET" and request.url.path == "/rest/v1/cow_observation_metrics":
            rows = [
                {
                    **row,
                    "created_at": "2026-06-20T09:00:00+00:00",
                    "updated_at": "2026-06-20T09:00:00+00:00",
                }
                for row in stored_metrics
            ]
            return httpx.Response(200, json=rows, request=request)
        if request.method == "GET" and request.url.path == "/rest/v1/analysis_findings":
            rows = [
                {
                    **row,
                    "created_at": "2026-06-20T09:00:00+00:00",
                }
                for row in stored_findings
            ]
            return httpx.Response(200, json=rows, request=request)

        if request.method == "DELETE" and request.url.path == "/rest/v1/cow_observation_metrics":
            stored_metrics = []
            return httpx.Response(204, request=request)
        if request.method == "POST" and request.url.path == "/rest/v1/cow_observation_metrics":
            stored_metrics = json.loads(request.content)
            rows = [
                {
                    **row,
                    "created_at": "2026-06-20T09:00:00+00:00",
                    "updated_at": "2026-06-20T09:00:00+00:00",
                }
                for row in stored_metrics
            ]
            return httpx.Response(201, json=rows, request=request)

        if request.method == "DELETE" and request.url.path == "/rest/v1/analysis_findings":
            if "id" not in request.url.params:
                stored_findings = []
            else:
                assert request.url.params["id"].startswith("in.(")
                stored_findings = [
                    finding
                    for finding in stored_findings
                    if str(finding["id"]) not in request.url.params["id"]
                ]
            return httpx.Response(204, request=request)
        if request.method == "POST" and request.url.path == "/rest/v1/analysis_findings":
            stored_findings = json.loads(request.content)
            rows = [
                {
                    **row,
                    "created_at": "2026-06-20T09:00:00+00:00",
                }
                for row in stored_findings
            ]
            return httpx.Response(201, json=rows, request=request)

        return httpx.Response(404, json={"message": "not found"}, request=request)

    async def run_flow() -> None:
        repository = SupabaseAnalysisRepository(
            Settings(
                NEXT_PUBLIC_SUPABASE_URL="https://example.supabase.co",
                NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY="publishable-key",
                SUPABASE_SECRET_KEY="sb_secret_test_key",
            ),
            transport=httpx.MockTransport(handler),
        )

        observations = await repository.list_observations(UUID(farm_id))
        assert len(observations) == 1
        assert observations[0].cow_id == "test_105717"

        metrics = await repository.replace_metrics(
            UUID(farm_id),
            [
                ObservationMetricRecord(
                    cow_observation_id=UUID(observation_id),
                    farm_id=UUID(farm_id),
                    cow_id="test_105717",
                    observation_date=date(2021, 12, 7),
                    actual_milk_kg=12.3,
                    milk_kg_rolling_3=13.77,
                    estimated_daily_margin=-0.62,
                    expected_milk_kg=20,
                    milk_gap_kg=7.7,
                    milk_loss_kg=7.7,
                    milk_loss_pct=38.5,
                    estimated_revenue_loss=3.62,
                    revenue_loss_eur_per_day=3.62,
                    recoverable_loss_estimate=3.62,
                    confidence_level="medium",
                    model_name="parity_dim_bin_average",
                    model_version="lactation_expectation_v1",
                )
            ],
        )
        assert metrics[0].milk_kg_rolling_3 == 13.77
        assert metrics[0].expected_milk_kg == 20

        findings = await repository.replace_findings(
            UUID(farm_id),
            [
                AnalysisFindingRecord(
                    farm_id=UUID(farm_id),
                    cow_id="test_105717",
                    observation_id=UUID(observation_id),
                    rule_id="scc_risk",
                    message_code="analysis.scc_risk",
                    category=FindingCategory.milk_quality_risk,
                    severity=FindingSeverity.urgent,
                    pattern=AlertPattern.chronic,
                    risk_score=91,
                    actionability_score=95,
                    evidence_json={"somatic_cell_count": 1218},
                    thresholds_json={"very_high_scc_threshold": 1000},
                )
            ],
        )
        assert findings[0].rule_id == "scc_risk"
        read_metrics = await repository.list_metrics(UUID(farm_id))
        assert read_metrics[0].recoverable_loss_estimate == 3.62
        read_findings = await repository.list_findings(UUID(farm_id), cow_id="test_105717")
        assert read_findings[0].rule_id == "scc_risk"

    asyncio.run(run_flow())
    assert [request.method for request in requests].count("DELETE") == 1
    assert [request.method for request in requests].count("POST") == 2
    delete_requests = [request for request in requests if request.method == "DELETE"]
    assert delete_requests[0].url.params["id"] == f"in.({stale_finding_id})"


def test_supabase_analysis_repository_paginates_observation_reads() -> None:
    farm_id = "11111111-1111-1111-1111-111111111111"
    requests: list[httpx.Request] = []

    def observation_row(index: int, cow_id: str) -> dict[str, Any]:
        return {
            "id": f"55555555-5555-5555-5555-{index:012d}",
            "farm_id": farm_id,
            "import_batch_id": None,
            "import_file_id": None,
            "cow_id": cow_id,
            "observation_date": "2026-07-01",
            "lactation_number": 2,
            "lactation_record_number": 1,
            "days_in_milk": 30,
            "milk_kg": 30,
            "ecm_kg": None,
            "fat_pct": None,
            "protein_pct": None,
            "fat_protein_ratio": None,
            "lactose_pct": None,
            "somatic_cell_count": None,
            "urea": None,
            "status": None,
            "dry": False,
            "note": None,
            "source_type": "imported",
            "scc_unit": "unknown",
            "parity": 2,
            "lactation_stage": "early",
            "ration_group": None,
            "feed_cost_eur": None,
            "medicine_cost_eur": None,
            "vet_cost_eur": None,
            "other_cost_eur": None,
            "discarded_milk_kg": None,
            "withdrawal_until": None,
            "data_quality_flags": [],
            "source_file": f"{cow_id}.csv",
            "source_record_key": f"{cow_id}:2026-07-01:2:30",
            "created_at": "2026-07-10T09:00:00+00:00",
            "updated_at": "2026-07-10T09:00:00+00:00",
        }

    first_page = [observation_row(index, f"test_{index}") for index in range(1000)]
    second_page = [observation_row(1001, "9994")]

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        offset = int(request.url.params.get("offset", "0"))
        if request.method == "GET" and request.url.path == "/rest/v1/cow_observations":
            return httpx.Response(200, json=first_page if offset == 0 else second_page, request=request)
        return httpx.Response(404, json={"message": "not found"}, request=request)

    async def run_flow() -> None:
        repository = SupabaseAnalysisRepository(
            Settings(
                NEXT_PUBLIC_SUPABASE_URL="https://example.supabase.co",
                NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY="publishable-key",
                SUPABASE_SECRET_KEY="sb_secret_test_key",
            ),
            transport=httpx.MockTransport(handler),
        )
        observations = await repository.list_observations(UUID(farm_id))
        assert len(observations) == 1001
        assert observations[-1].cow_id == "9994"

    asyncio.run(run_flow())
    observation_requests = [request for request in requests if request.url.path == "/rest/v1/cow_observations"]
    assert [request.url.params["offset"] for request in observation_requests] == ["0", "1000"]


def test_supabase_analysis_repository_batches_metric_upserts() -> None:
    farm_id = "11111111-1111-1111-1111-111111111111"
    requests: list[httpx.Request] = []

    def metric_record(index: int) -> ObservationMetricRecord:
        observation_id = UUID(f"55555555-5555-5555-5555-{index:012d}")
        return ObservationMetricRecord(
            cow_observation_id=observation_id,
            farm_id=UUID(farm_id),
            cow_id=f"test_{index}",
            observation_date=date(2026, 7, 1),
            actual_milk_kg=30,
            milk_kg_rolling_3=30,
            estimated_daily_margin=10,
            expected_milk_kg=32,
            milk_gap_kg=2,
            milk_loss_kg=2,
            milk_loss_pct=6.25,
            estimated_revenue_loss=0.94,
            revenue_loss_eur_per_day=0.94,
            recoverable_loss_estimate=0.47,
            confidence_level="medium",
            model_name="parity_dim_bin_average",
            model_version="lactation_expectation_v1",
        )

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.method == "POST" and request.url.path == "/rest/v1/cow_observation_metrics":
            rows = [
                {
                    **row,
                    "created_at": "2026-07-10T09:00:00+00:00",
                    "updated_at": "2026-07-10T09:00:00+00:00",
                }
                for row in json.loads(request.content)
            ]
            return httpx.Response(201, json=rows, request=request)
        return httpx.Response(404, json={"message": "not found"}, request=request)

    async def run_flow() -> None:
        repository = SupabaseAnalysisRepository(
            Settings(
                NEXT_PUBLIC_SUPABASE_URL="https://example.supabase.co",
                NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY="publishable-key",
                SUPABASE_SECRET_KEY="sb_secret_test_key",
            ),
            transport=httpx.MockTransport(handler),
        )
        metrics = await repository.replace_metrics(
            UUID(farm_id),
            [metric_record(index) for index in range(UPSERT_BATCH_SIZE + 1)],
        )
        assert len(metrics) == UPSERT_BATCH_SIZE + 1

    asyncio.run(run_flow())
    metric_upserts = [
        request
        for request in requests
        if request.method == "POST" and request.url.path == "/rest/v1/cow_observation_metrics"
    ]
    assert [len(json.loads(request.content)) for request in metric_upserts] == [UPSERT_BATCH_SIZE, 1]
