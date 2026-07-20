from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.core.auth import CurrentUser, get_current_user
from backend.app.main import create_app
from backend.app.repositories.analysis import InMemoryAnalysisRepository, get_analysis_repository
from backend.app.repositories.farms import InMemoryFarmRepository, get_farm_repository
from backend.app.repositories.imports import InMemoryImportRepository, get_import_repository
from backend.app.repositories.memory import InMemoryFarmMemoryRepository, get_farm_memory_repository
from backend.app.repositories.settings import InMemorySettingsRepository, get_settings_repository
from backend.app.repositories.tasks import InMemoryTaskRepository, get_task_repository


CSV_TEST_105717_PATH = Path(__file__).resolve().parents[2] / "data" / "csv" / "test_105717.csv"


@pytest.fixture
def client() -> Iterator[TestClient]:
    app = create_app()
    farm_repository = InMemoryFarmRepository()
    import_repository = InMemoryImportRepository()
    analysis_repository = InMemoryAnalysisRepository(import_repository)
    settings_repository = InMemorySettingsRepository()
    task_repository = InMemoryTaskRepository()
    memory_repository = InMemoryFarmMemoryRepository()
    current_user = CurrentUser(id="owner-user", email="owner@example.com", claims={})

    async def fake_user() -> CurrentUser:
        return current_user

    app.dependency_overrides[get_current_user] = fake_user
    app.dependency_overrides[get_farm_repository] = lambda: farm_repository
    app.dependency_overrides[get_import_repository] = lambda: import_repository
    app.dependency_overrides[get_analysis_repository] = lambda: analysis_repository
    app.dependency_overrides[get_settings_repository] = lambda: settings_repository
    app.dependency_overrides[get_task_repository] = lambda: task_repository
    app.dependency_overrides[get_farm_memory_repository] = lambda: memory_repository

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


def _create_farm_and_import(client: TestClient) -> str:
    create_response = client.post("/api/farms", json={"name": "Hof Beispiel"})
    assert create_response.status_code == 201
    farm_id = create_response.json()["id"]

    with CSV_TEST_105717_PATH.open("rb") as handle:
        import_response = client.post(
            f"/api/farms/{farm_id}/imports/csv",
            files={"files": ("test_105717.csv", handle, "text/csv")},
        )

    assert import_response.status_code == 201
    return farm_id


def test_latest_analysis_flags_cow_test_105717_and_returns_bottleneck(client: TestClient) -> None:
    farm_id = _create_farm_and_import(client)

    run_response = client.post(f"/api/farms/{farm_id}/analysis/run")
    assert run_response.status_code == 200

    response = client.get(f"/api/farms/{farm_id}/analysis/latest")
    assert response.status_code == 200
    payload = response.json()

    assert payload["observations_analyzed"] > 10
    assert payload["bottleneck"]["rule_id"] in {"low_milk", "low_margin", "scc_risk"}
    assert payload["bottleneck"]["economic_impact_estimate"] is not None
    assert payload["cows_needing_attention"]
    assert payload["cow_snapshots"]
    assert payload["herd_milk_series"]
    assert {
        "observation_date",
        "actual_milk_kg",
        "expected_milk_kg",
        "milk_gap_kg",
    }.issubset(payload["herd_milk_series"][-1])

    top_cow = payload["cows_needing_attention"][0]
    assert top_cow["cow_id"] == "test_105717"
    assert top_cow["severity"] in {"review", "urgent"}
    assert top_cow["expected_milk_kg"] is not None
    assert "milk_gap_kg" in top_cow
    assert "recoverable_loss_estimate" in top_cow
    assert top_cow["confidence_level"] in {"high", "medium", "low"}
    assert top_cow["priority_score"] >= top_cow["max_risk_score"] * 0.25

    latest_findings = {finding["rule_id"]: finding for finding in top_cow["findings"]}
    assert "scc_risk" in latest_findings
    assert latest_findings["scc_risk"]["pattern"] in {"repeated", "chronic", "worsening"}
    assert latest_findings["scc_risk"]["evidence_json"]["scc_rolling_3"] is not None

    best_snapshot = payload["cow_snapshots"][0]
    worst_snapshot = payload["cow_snapshots"][-1]
    assert best_snapshot["performance_score"] >= worst_snapshot["performance_score"]
    assert "estimated_daily_margin" in best_snapshot
    assert "milk_kg" in best_snapshot
    assert "expected_milk_kg" in best_snapshot


def test_import_refreshes_latest_analysis_without_manual_run(client: TestClient) -> None:
    farm_id = _create_farm_and_import(client)

    first_latest = client.get(f"/api/farms/{farm_id}/analysis/latest")
    second_latest = client.get(f"/api/farms/{farm_id}/analysis/latest")

    assert first_latest.status_code == 200
    assert second_latest.status_code == 200
    assert first_latest.json()["findings"]
    assert second_latest.json()["findings"] == first_latest.json()["findings"]


def test_cow_analysis_includes_metrics_and_severe_scc_history(client: TestClient) -> None:
    farm_id = _create_farm_and_import(client)
    run_response = client.post(f"/api/farms/{farm_id}/analysis/run")
    assert run_response.status_code == 200

    response = client.get(f"/api/farms/{farm_id}/analysis/cows/test_105717")
    assert response.status_code == 200
    payload = response.json()

    assert payload["cow_id"] == "test_105717"
    assert payload["latest_observation_date"] == "2021-12-07"
    assert payload["metrics"]
    assert payload["metrics"][0]["milk_kg_rolling_3"] is not None
    assert payload["metrics"][0]["estimated_daily_margin"] is not None
    assert payload["metrics"][0]["expected_milk_kg"] is not None
    assert payload["metrics"][0]["confidence_level"] in {"high", "medium", "low"}

    scc_findings = [finding for finding in payload["findings"] if finding["rule_id"] == "scc_risk"]
    assert scc_findings
    severe_history = [
        finding
        for finding in scc_findings
        if finding["severity"] == "urgent"
        and finding["evidence_json"]["somatic_cell_count"] >= 5000
    ]
    assert severe_history
    assert severe_history[0]["pattern"] in {"new", "worsening", "repeated", "chronic"}


def test_unknown_cow_returns_not_found(client: TestClient) -> None:
    farm_id = _create_farm_and_import(client)
    run_response = client.post(f"/api/farms/{farm_id}/analysis/run")
    assert run_response.status_code == 200

    response = client.get(f"/api/farms/{farm_id}/analysis/cows/does-not-exist")
    assert response.status_code == 404


def test_weekly_roi_summary_is_deterministic(client: TestClient) -> None:
    farm_id = _create_farm_and_import(client)
    assert client.post(f"/api/farms/{farm_id}/analysis/run").status_code == 200

    response = client.get(f"/api/farms/{farm_id}/analysis/weekly-roi")
    assert response.status_code == 200
    payload = response.json()
    assert payload["detected_recoverable_loss"] >= 0
    assert payload["actions_completed"] == 0
    assert "next_week_bottlenecks" in payload


def test_weekly_roi_summary_uses_import_refreshed_analysis(client: TestClient) -> None:
    farm_id = _create_farm_and_import(client)

    response = client.get(f"/api/farms/{farm_id}/analysis/weekly-roi")
    assert response.status_code == 200
    payload = response.json()
    assert payload["detected_recoverable_loss"] >= 0
    assert payload["unresolved_cows"] >= 0
