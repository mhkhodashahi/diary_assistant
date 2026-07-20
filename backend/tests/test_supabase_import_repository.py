import asyncio
import json
from typing import Any
from uuid import UUID

import httpx

from backend.app.core.config import Settings
from backend.app.domain.imports import ImportBatchStatus, ImportFileStatus, ImportWarningCreate, ObservationUpsert
from backend.app.repositories.imports import SupabaseImportRepository


def test_supabase_import_repository_persists_batches_warnings_and_observations() -> None:
    farm_id = "11111111-1111-1111-1111-111111111111"
    batch_id = "22222222-2222-2222-2222-222222222222"
    file_id = "33333333-3333-3333-3333-333333333333"
    warning_id = "44444444-4444-4444-4444-444444444444"
    observation_id = "55555555-5555-5555-5555-555555555555"
    created_at = "2026-06-19T16:00:00+00:00"
    batches: dict[str, dict[str, Any]] = {}
    files: dict[str, dict[str, Any]] = {}
    warnings: dict[str, dict[str, Any]] = {}
    observations: dict[tuple[str, str, str, int, int], dict[str, Any]] = {}
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        assert request.headers["apikey"] == "sb_secret_test_key"
        assert "authorization" not in request.headers

        if request.method == "POST" and request.url.path == "/rest/v1/import_batches":
            payload = json.loads(request.content)
            row = {
                "id": batch_id,
                "farm_id": payload["farm_id"],
                "created_by_user_id": payload["created_by_user_id"],
                "status": payload["status"],
                "files_count": payload["files_count"],
                "observations_imported": 0,
                "observations_updated": 0,
                "skipped_rows": 0,
                "warnings_count": 0,
                "report_json": {},
                "created_at": created_at,
                "completed_at": None,
            }
            batches[batch_id] = row
            return httpx.Response(201, json=[row], request=request)

        if request.method == "PATCH" and request.url.path == "/rest/v1/import_batches":
            payload = json.loads(request.content)
            row = {**batches[batch_id], **payload}
            batches[batch_id] = row
            return httpx.Response(200, json=[row], request=request)

        if request.method == "POST" and request.url.path == "/rest/v1/import_files":
            payload = json.loads(request.content)
            row = {
                "id": file_id,
                "farm_id": payload["farm_id"],
                "import_batch_id": payload["import_batch_id"],
                "source_filename": payload["source_filename"],
                "detected_cow_id": payload["detected_cow_id"],
                "file_hash": payload["file_hash"],
                "status": "created",
                "observations_imported": 0,
                "observations_updated": 0,
                "skipped_rows": 0,
                "warnings_count": 0,
                "created_at": created_at,
            }
            files[file_id] = row
            return httpx.Response(201, json=[row], request=request)

        if request.method == "PATCH" and request.url.path == "/rest/v1/import_files":
            payload = json.loads(request.content)
            row = {**files[file_id], **payload}
            files[file_id] = row
            return httpx.Response(200, json=[row], request=request)

        if request.method == "POST" and request.url.path == "/rest/v1/import_warnings":
            payload = json.loads(request.content)
            row = {**payload, "id": warning_id, "created_at": created_at}
            warnings[warning_id] = row
            return httpx.Response(201, json=[row], request=request)

        if request.method == "GET" and request.url.path == "/rest/v1/cow_observations":
            params = request.url.params
            key = (
                params["farm_id"].removeprefix("eq."),
                params["cow_id"].removeprefix("eq."),
                params["observation_date"].removeprefix("eq."),
                int(params["lactation_number"].removeprefix("eq.")),
                int(params["days_in_milk"].removeprefix("eq.")),
            )
            row = observations.get(key)
            return httpx.Response(200, json=[row] if row else [], request=request)

        if request.method == "POST" and request.url.path == "/rest/v1/cow_observations":
            payload = json.loads(request.content)
            key = (
                payload["farm_id"],
                payload["cow_id"],
                payload["observation_date"],
                payload["lactation_number"],
                payload["days_in_milk"],
            )
            row = {
                **payload,
                "id": observation_id,
                "created_at": created_at,
                "updated_at": created_at,
            }
            observations[key] = row
            return httpx.Response(201, json=[row], request=request)

        if request.method == "PATCH" and request.url.path == "/rest/v1/cow_observations":
            payload = json.loads(request.content)
            existing = next(iter(observations.values()))
            key = (
                payload["farm_id"],
                payload["cow_id"],
                payload["observation_date"],
                payload["lactation_number"],
                payload["days_in_milk"],
            )
            row = {**existing, **payload}
            observations[key] = row
            return httpx.Response(200, json=[row], request=request)

        return httpx.Response(404, json={"message": "not found"}, request=request)

    async def run_flow() -> None:
        repository = SupabaseImportRepository(
            Settings(
                NEXT_PUBLIC_SUPABASE_URL="https://example.supabase.co",
                NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY="publishable-key",
                SUPABASE_SECRET_KEY="sb_secret_test_key",
            ),
            transport=httpx.MockTransport(handler),
        )

        batch = await repository.create_batch(UUID(farm_id), farm_id, 1)
        assert str(batch.id) == batch_id

        import_file = await repository.create_import_file(
            UUID(farm_id),
            UUID(batch_id),
            "test_105717.csv",
            "test_105717",
            "file-hash",
        )
        assert str(import_file.id) == file_id

        warning = await repository.add_warning(
            ImportWarningCreate(
                farm_id=UUID(farm_id),
                import_batch_id=UUID(batch_id),
                import_file_id=UUID(file_id),
                row_number=4,
                warning_code="import.row_skipped",
                message="Skipped row.",
                details_json={"source_filename": "test_105717.csv"},
            )
        )
        assert str(warning.id) == warning_id

        created_observation, created = await repository.upsert_observation(
            ObservationUpsert(
                farm_id=UUID(farm_id),
                import_batch_id=UUID(batch_id),
                import_file_id=UUID(file_id),
                cow_id="test_105717",
                observation_date="2021-12-07",
                lactation_number=7,
                lactation_record_number=17,
                days_in_milk=492,
                milk_kg=12.3,
                ecm_kg=13.5,
                fat_pct=4.55,
                protein_pct=3.95,
                fat_protein_ratio=1.15,
                lactose_pct=4.11,
                somatic_cell_count=1218,
                urea=228,
                status="0",
                dry=False,
                lactation_stage="late",
                parity=7,
                source_file="test_105717.csv",
                source_record_key="test_105717:2021-12-07:7:492",
            )
        )
        assert created is True
        assert str(created_observation.id) == observation_id

        updated_observation, created = await repository.upsert_observation(
            ObservationUpsert(
                farm_id=UUID(farm_id),
                import_batch_id=UUID(batch_id),
                import_file_id=UUID(file_id),
                cow_id="test_105717",
                observation_date="2021-12-07",
                lactation_number=7,
                lactation_record_number=17,
                days_in_milk=492,
                milk_kg=18.1,
                ecm_kg=19.2,
                fat_pct=4.55,
                protein_pct=3.95,
                fat_protein_ratio=1.15,
                lactose_pct=4.11,
                somatic_cell_count=1218,
                urea=228,
                status="0",
                dry=False,
                lactation_stage="late",
                parity=7,
                source_file="test_105717.csv",
                source_record_key="test_105717:2021-12-07:7:492",
            )
        )
        assert created is False
        assert updated_observation.milk_kg == 18.1

        completed_file = await repository.complete_import_file(
            UUID(file_id),
            status=ImportFileStatus.imported,
            observations_imported=1,
            observations_updated=1,
            skipped_rows=1,
            warnings_count=1,
        )
        assert completed_file.observations_updated == 1

        completed_batch = await repository.complete_batch(
            UUID(batch_id),
            status=ImportBatchStatus.completed,
            observations_imported=1,
            observations_updated=1,
            skipped_rows=1,
            warnings_count=1,
            report_json={"files_count": 1},
        )
        assert completed_batch.status == ImportBatchStatus.completed
        assert completed_batch.report_json == {"files_count": 1}

    asyncio.run(run_flow())
    assert [request.method for request in requests].count("POST") == 4
