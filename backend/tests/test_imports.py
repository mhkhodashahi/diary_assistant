from pathlib import Path
from uuid import UUID

from fastapi.testclient import TestClient

from backend.app.core.auth import CurrentUser, get_current_user
from backend.app.main import create_app
from backend.app.repositories.analysis import InMemoryAnalysisRepository, get_analysis_repository
from backend.app.repositories.farms import InMemoryFarmRepository, get_farm_repository
from backend.app.repositories.imports import InMemoryImportRepository, get_import_repository
from backend.app.repositories.memory import InMemoryFarmMemoryRepository, get_farm_memory_repository
from backend.app.repositories.settings import InMemorySettingsRepository, get_settings_repository
from backend.app.repositories.tasks import InMemoryTaskRepository, get_task_repository
from backend.app.services.imports import CowCsvParser


CSV_TEST_105717_PATH = Path(__file__).resolve().parents[2] / "data" / "csv" / "test_105717.csv"


class AnalysisBackedTaskRepository(InMemoryTaskRepository):
    def __init__(self, analysis_repository: InMemoryAnalysisRepository) -> None:
        super().__init__()
        self._analysis_repository = analysis_repository

    async def list_findings(self, farm_id: UUID):
        return await self._analysis_repository.list_findings(farm_id)


def _fake_user() -> CurrentUser:
    return CurrentUser(
        id="11111111-1111-1111-1111-111111111111",
        email="owner@example.com",
        claims={},
    )


def test_parser_normalizes_measurement_rows_and_skips_dry_markers() -> None:
    parser = CowCsvParser()
    parsed = parser.parse("test_105717.csv", CSV_TEST_105717_PATH.read_bytes())

    assert parsed.detected_cow_id == "test_105717"
    assert parsed.observations
    assert parsed.observations[0].observation_date.isoformat() == "2021-12-07"
    assert parsed.observations[0].lactation_number == 7
    assert parsed.observations[0].lactation_record_number == 17
    assert parsed.observations[0].days_in_milk == 492
    assert parsed.observations[0].somatic_cell_count == 1218
    assert parsed.observations[0].lactation_stage == "late"

    flagged_row = next(
        observation
        for observation in parsed.observations
        if observation.observation_date.isoformat() == "2021-02-02"
    )
    assert "missing_lactose_pct" in flagged_row.data_quality_flags
    assert "missing_somatic_cell_count" in flagged_row.data_quality_flags
    assert "missing_urea" in flagged_row.data_quality_flags

    warning_codes = {warning.warning_code for warning in parsed.warnings}
    assert "import.row_skipped" in warning_codes
    assert "import.data_quality_flags" in warning_codes
    assert parsed.skipped_rows > 0


def test_import_csv_endpoint_persists_import_report() -> None:
    app = create_app()
    farm_repository = InMemoryFarmRepository()
    import_repository = InMemoryImportRepository()
    analysis_repository = InMemoryAnalysisRepository(import_repository)
    settings_repository = InMemorySettingsRepository()
    task_repository = AnalysisBackedTaskRepository(analysis_repository)
    memory_repository = InMemoryFarmMemoryRepository()

    app.dependency_overrides[get_current_user] = lambda: _fake_user()
    app.dependency_overrides[get_farm_repository] = lambda: farm_repository
    app.dependency_overrides[get_import_repository] = lambda: import_repository
    app.dependency_overrides[get_analysis_repository] = lambda: analysis_repository
    app.dependency_overrides[get_settings_repository] = lambda: settings_repository
    app.dependency_overrides[get_task_repository] = lambda: task_repository
    app.dependency_overrides[get_farm_memory_repository] = lambda: memory_repository

    with TestClient(app) as client:
        create_response = client.post("/api/farms", json={"name": "Hof Beispiel"})
        assert create_response.status_code == 201
        farm_id = create_response.json()["id"]

        with CSV_TEST_105717_PATH.open("rb") as handle:
            import_response = client.post(
                f"/api/farms/{farm_id}/imports/csv",
                files={"files": ("test_105717.csv", handle, "text/csv")},
            )

    app.dependency_overrides.clear()

    assert import_response.status_code == 201
    payload = import_response.json()
    assert payload["batch"]["status"] == "completed"
    assert payload["batch"]["files_count"] == 1
    assert payload["batch"]["observations_imported"] > 0
    assert payload["batch"]["warnings_count"] > 0
    assert payload["files"][0]["detected_cow_id"] == "test_105717"
    assert payload["files"][0]["status"] == "imported"
    assert payload["warnings"]
    assert len(import_repository.observations) == payload["batch"]["observations_imported"]
    assert len(analysis_repository.metrics) == payload["batch"]["observations_imported"]
    assert analysis_repository.findings
    assert task_repository.tasks


def test_reimport_overwrites_existing_observation() -> None:
    app = create_app()
    farm_repository = InMemoryFarmRepository()
    import_repository = InMemoryImportRepository()
    analysis_repository = InMemoryAnalysisRepository(import_repository)
    settings_repository = InMemorySettingsRepository()
    task_repository = AnalysisBackedTaskRepository(analysis_repository)
    memory_repository = InMemoryFarmMemoryRepository()

    app.dependency_overrides[get_current_user] = lambda: _fake_user()
    app.dependency_overrides[get_farm_repository] = lambda: farm_repository
    app.dependency_overrides[get_import_repository] = lambda: import_repository
    app.dependency_overrides[get_analysis_repository] = lambda: analysis_repository
    app.dependency_overrides[get_settings_repository] = lambda: settings_repository
    app.dependency_overrides[get_task_repository] = lambda: task_repository
    app.dependency_overrides[get_farm_memory_repository] = lambda: memory_repository

    first_csv = """MLP,,,,,,,,,,,,,,
Datum,,Tag,Mkg,ECM,Fett%,Eiweiß%,F/E,Laktose%,Zellzahl,Harnstoff,Status,Trocken,LMU,Notiz
-,Lakt. : 7 (17),,,,,,,,,,,,,
,2021-12-07 00:00:00,492,12.3,13.5,4.55,3.95,1.15,4.11,1218,228,0,,,
"""
    second_csv = """MLP,,,,,,,,,,,,,,
Datum,,Tag,Mkg,ECM,Fett%,Eiweiß%,F/E,Laktose%,Zellzahl,Harnstoff,Status,Trocken,LMU,Notiz
-,Lakt. : 7 (17),,,,,,,,,,,,,
,2021-12-07 00:00:00,492,18.1,19.2,4.55,3.95,1.15,4.11,1218,228,0,,updated value,
"""

    with TestClient(app) as client:
        create_response = client.post("/api/farms", json={"name": "Hof Beispiel"})
        assert create_response.status_code == 201
        farm_id = create_response.json()["id"]

        first_response = client.post(
            f"/api/farms/{farm_id}/imports/csv",
            files={"files": ("test_105717.csv", first_csv, "text/csv")},
        )
        second_response = client.post(
            f"/api/farms/{farm_id}/imports/csv",
            files={"files": ("test_105717.csv", second_csv, "text/csv")},
        )

    app.dependency_overrides.clear()

    assert first_response.status_code == 201
    assert second_response.status_code == 201
    assert first_response.json()["batch"]["observations_imported"] == 1
    assert first_response.json()["batch"]["observations_updated"] == 0
    assert second_response.json()["batch"]["observations_imported"] == 0
    assert second_response.json()["batch"]["observations_updated"] == 1

    farm_uuid = UUID(farm_id)
    stored = import_repository.observations[(farm_uuid, "test_105717", "2021-12-07", 7, 492)]
    assert stored.milk_kg == 18.1
    assert stored.ecm_kg == 19.2
    metric = next(iter(analysis_repository.metrics.values()))
    assert metric.actual_milk_kg == 18.1
    assert metric.expected_milk_kg is not None
