from datetime import datetime, timezone
from typing import Any, Protocol
from uuid import UUID

import httpx
from fastapi import Depends

from backend.app.core.config import Settings, get_settings
from backend.app.domain.imports import (
    CowObservation,
    ImportBatchRecord,
    ImportBatchStatus,
    ImportFileRecord,
    ImportFileStatus,
    ImportWarningCreate,
    ImportWarningRecord,
    ObservationUpsert,
)


class ImportRepository(Protocol):
    async def create_batch(self, farm_id: UUID, created_by_user_id: str, files_count: int) -> ImportBatchRecord:
        ...

    async def complete_batch(
        self,
        batch_id: UUID,
        *,
        status: ImportBatchStatus,
        observations_imported: int,
        observations_updated: int,
        skipped_rows: int,
        warnings_count: int,
        report_json: dict[str, object],
    ) -> ImportBatchRecord:
        ...

    async def create_import_file(
        self,
        farm_id: UUID,
        import_batch_id: UUID,
        source_filename: str,
        detected_cow_id: str | None,
        file_hash: str,
    ) -> ImportFileRecord:
        ...

    async def complete_import_file(
        self,
        import_file_id: UUID,
        *,
        status: ImportFileStatus,
        observations_imported: int,
        observations_updated: int,
        skipped_rows: int,
        warnings_count: int,
    ) -> ImportFileRecord:
        ...

    async def add_warning(self, data: ImportWarningCreate) -> ImportWarningRecord:
        ...

    async def upsert_observation(self, data: ObservationUpsert) -> tuple[CowObservation, bool]:
        ...


class InMemoryImportRepository:
    def __init__(self) -> None:
        self.batches: dict[UUID, ImportBatchRecord] = {}
        self.files: dict[UUID, ImportFileRecord] = {}
        self.warnings: dict[UUID, ImportWarningRecord] = {}
        self.observations: dict[tuple[UUID, str, str, int, int], CowObservation] = {}

    async def create_batch(self, farm_id: UUID, created_by_user_id: str, files_count: int) -> ImportBatchRecord:
        batch = ImportBatchRecord(
            farm_id=farm_id,
            created_by_user_id=created_by_user_id,
            status=ImportBatchStatus.processing,
            files_count=files_count,
            report_json={},
        )
        self.batches[batch.id] = batch
        return batch

    async def complete_batch(
        self,
        batch_id: UUID,
        *,
        status: ImportBatchStatus,
        observations_imported: int,
        observations_updated: int,
        skipped_rows: int,
        warnings_count: int,
        report_json: dict[str, object],
    ) -> ImportBatchRecord:
        batch = self.batches[batch_id]
        updated = batch.model_copy(
            update={
                "status": status,
                "observations_imported": observations_imported,
                "observations_updated": observations_updated,
                "skipped_rows": skipped_rows,
                "warnings_count": warnings_count,
                "report_json": report_json,
                "completed_at": datetime.now(timezone.utc),
            }
        )
        self.batches[batch_id] = updated
        return updated

    async def create_import_file(
        self,
        farm_id: UUID,
        import_batch_id: UUID,
        source_filename: str,
        detected_cow_id: str | None,
        file_hash: str,
    ) -> ImportFileRecord:
        record = ImportFileRecord(
            farm_id=farm_id,
            import_batch_id=import_batch_id,
            source_filename=source_filename,
            detected_cow_id=detected_cow_id,
            file_hash=file_hash,
        )
        self.files[record.id] = record
        return record

    async def complete_import_file(
        self,
        import_file_id: UUID,
        *,
        status: ImportFileStatus,
        observations_imported: int,
        observations_updated: int,
        skipped_rows: int,
        warnings_count: int,
    ) -> ImportFileRecord:
        record = self.files[import_file_id]
        updated = record.model_copy(
            update={
                "status": status,
                "observations_imported": observations_imported,
                "observations_updated": observations_updated,
                "skipped_rows": skipped_rows,
                "warnings_count": warnings_count,
            }
        )
        self.files[import_file_id] = updated
        return updated

    async def add_warning(self, data: ImportWarningCreate) -> ImportWarningRecord:
        warning = ImportWarningRecord.model_validate(data.model_dump())
        self.warnings[warning.id] = warning
        return warning

    async def upsert_observation(self, data: ObservationUpsert) -> tuple[CowObservation, bool]:
        key = (
            data.farm_id,
            data.cow_id,
            data.observation_date.isoformat(),
            data.lactation_number,
            data.days_in_milk,
        )
        existing = self.observations.get(key)
        if existing is None:
            created = CowObservation.model_validate(data.model_dump())
            self.observations[key] = created
            return created, True

        updated = existing.model_copy(
            update={**data.model_dump(), "id": existing.id, "created_at": existing.created_at}
        )
        self.observations[key] = updated
        return updated, False


class SupabaseImportRepository:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        if not settings.supabase_url:
            raise RuntimeError("NEXT_PUBLIC_SUPABASE_URL is required for Supabase import persistence.")
        if not settings.supabase_secret_key:
            raise RuntimeError("SUPABASE_SECRET_KEY is required for Supabase import persistence.")

        self._rest_url = f"{settings.supabase_url.rstrip('/')}/rest/v1"
        self._transport = transport
        self._headers = {
            "apikey": settings.supabase_secret_key,
            "Content-Type": "application/json",
        }

    async def create_batch(self, farm_id: UUID, created_by_user_id: str, files_count: int) -> ImportBatchRecord:
        row = await self._insert_one(
            "import_batches",
            {
                "farm_id": str(farm_id),
                "created_by_user_id": created_by_user_id,
                "status": ImportBatchStatus.processing.value,
                "files_count": files_count,
            },
        )
        return ImportBatchRecord.model_validate(row)

    async def complete_batch(
        self,
        batch_id: UUID,
        *,
        status: ImportBatchStatus,
        observations_imported: int,
        observations_updated: int,
        skipped_rows: int,
        warnings_count: int,
        report_json: dict[str, object],
    ) -> ImportBatchRecord:
        rows = await self._request(
            "PATCH",
            "import_batches",
            params={"id": f"eq.{batch_id}", "select": "*"},
            json={
                "status": status.value,
                "observations_imported": observations_imported,
                "observations_updated": observations_updated,
                "skipped_rows": skipped_rows,
                "warnings_count": warnings_count,
                "report_json": report_json,
                "completed_at": datetime.now(timezone.utc).isoformat(),
            },
            headers={"Prefer": "return=representation"},
        )
        return ImportBatchRecord.model_validate(rows[0])

    async def create_import_file(
        self,
        farm_id: UUID,
        import_batch_id: UUID,
        source_filename: str,
        detected_cow_id: str | None,
        file_hash: str,
    ) -> ImportFileRecord:
        row = await self._insert_one(
            "import_files",
            {
                "farm_id": str(farm_id),
                "import_batch_id": str(import_batch_id),
                "source_filename": source_filename,
                "detected_cow_id": detected_cow_id,
                "file_hash": file_hash,
            },
        )
        return ImportFileRecord.model_validate(row)

    async def complete_import_file(
        self,
        import_file_id: UUID,
        *,
        status: ImportFileStatus,
        observations_imported: int,
        observations_updated: int,
        skipped_rows: int,
        warnings_count: int,
    ) -> ImportFileRecord:
        rows = await self._request(
            "PATCH",
            "import_files",
            params={"id": f"eq.{import_file_id}", "select": "*"},
            json={
                "status": status.value,
                "observations_imported": observations_imported,
                "observations_updated": observations_updated,
                "skipped_rows": skipped_rows,
                "warnings_count": warnings_count,
            },
            headers={"Prefer": "return=representation"},
        )
        return ImportFileRecord.model_validate(rows[0])

    async def add_warning(self, data: ImportWarningCreate) -> ImportWarningRecord:
        row = await self._insert_one("import_warnings", data.model_dump(mode="json"))
        return ImportWarningRecord.model_validate(row)

    async def upsert_observation(self, data: ObservationUpsert) -> tuple[CowObservation, bool]:
        params = {
            "select": "*",
            "farm_id": f"eq.{data.farm_id}",
            "cow_id": f"eq.{data.cow_id}",
            "observation_date": f"eq.{data.observation_date.isoformat()}",
            "lactation_number": f"eq.{data.lactation_number}",
            "days_in_milk": f"eq.{data.days_in_milk}",
            "limit": "1",
        }
        existing_rows = await self._request("GET", "cow_observations", params=params)
        payload = data.model_dump(mode="json")
        if not existing_rows:
            row = await self._insert_one("cow_observations", payload)
            return CowObservation.model_validate(row), True

        existing = existing_rows[0]
        rows = await self._request(
            "PATCH",
            "cow_observations",
            params={"id": f"eq.{existing['id']}", "select": "*"},
            json=payload,
            headers={"Prefer": "return=representation"},
        )
        return CowObservation.model_validate(rows[0]), False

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


def get_import_repository(settings: Settings = Depends(get_settings)) -> ImportRepository:
    return SupabaseImportRepository(settings)
