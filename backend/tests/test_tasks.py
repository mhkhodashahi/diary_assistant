import asyncio
from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.app.core.auth import CurrentUser, get_current_user
from backend.app.domain.analysis import AlertPattern, AnalysisFindingRecord, FindingCategory, FindingSeverity
from backend.app.main import create_app
from backend.app.repositories.analysis import InMemoryAnalysisRepository, get_analysis_repository
from backend.app.repositories.farms import InMemoryFarmRepository, get_farm_repository
from backend.app.repositories.imports import InMemoryImportRepository, get_import_repository
from backend.app.repositories.memory import InMemoryFarmMemoryRepository, get_farm_memory_repository
from backend.app.repositories.settings import InMemorySettingsRepository, get_settings_repository
from backend.app.repositories.tasks import InMemoryTaskRepository, get_task_repository
from backend.app.services.tasks import TaskService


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
    current_user = {"id": "owner-user", "email": "owner@example.com"}

    async def fake_user() -> CurrentUser:
        return CurrentUser(id=current_user["id"], email=current_user["email"], claims={})

    app.dependency_overrides[get_current_user] = fake_user
    app.dependency_overrides[get_farm_repository] = lambda: farm_repository
    app.dependency_overrides[get_import_repository] = lambda: import_repository
    app.dependency_overrides[get_analysis_repository] = lambda: analysis_repository
    app.dependency_overrides[get_settings_repository] = lambda: settings_repository
    app.dependency_overrides[get_task_repository] = lambda: task_repository
    app.dependency_overrides[get_farm_memory_repository] = lambda: memory_repository

    with TestClient(app) as test_client:
        test_client.task_repository = task_repository  # type: ignore[attr-defined]
        test_client.analysis_repository = analysis_repository  # type: ignore[attr-defined]
        test_client.memory_repository = memory_repository  # type: ignore[attr-defined]
        test_client.current_user = current_user  # type: ignore[attr-defined]
        yield test_client

    app.dependency_overrides.clear()


def _prepare_findings(client: TestClient) -> str:
    create_response = client.post("/api/farms", json={"name": "Hof Beispiel"})
    assert create_response.status_code == 201
    farm_id = create_response.json()["id"]

    with CSV_TEST_105717_PATH.open("rb") as handle:
        import_response = client.post(
            f"/api/farms/{farm_id}/imports/csv",
            files={"files": ("test_105717.csv", handle, "text/csv")},
        )
    assert import_response.status_code == 201

    analysis_response = client.post(f"/api/farms/{farm_id}/analysis/run")
    assert analysis_response.status_code == 200
    client.task_repository.findings = list(client.analysis_repository.findings)  # type: ignore[attr-defined]
    return farm_id


def test_generate_tasks_creates_urgent_scc_task(client: TestClient) -> None:
    farm_id = _prepare_findings(client)

    response = client.post(f"/api/farms/{farm_id}/tasks/generate")
    assert response.status_code == 201
    payload = response.json()
    assert payload
    assert any(task["task_type"] == "urgent_action" for task in payload)
    assert any(task["title"] == "Udder-health alert" for task in payload)

    list_response = client.get(f"/api/farms/{farm_id}/tasks")
    assert list_response.status_code == 200
    listed = list_response.json()
    assert listed
    assert listed[0]["priority_score"] >= listed[-1]["priority_score"]


def test_dismissed_task_is_not_recreated_without_new_evidence(client: TestClient) -> None:
    farm_id = _prepare_findings(client)

    first_generation = client.post(f"/api/farms/{farm_id}/tasks/generate")
    assert first_generation.status_code == 201
    created_tasks = first_generation.json()
    first_task_id = created_tasks[0]["id"]

    dismiss_response = client.post(
        f"/api/farms/{farm_id}/tasks/{first_task_id}/dismiss",
        json={"note": "already checked"},
    )
    assert dismiss_response.status_code == 200
    assert dismiss_response.json()["task"]["status"] == "dismissed"

    second_generation = client.post(f"/api/farms/{farm_id}/tasks/generate")
    assert second_generation.status_code == 201
    assert second_generation.json() == []

    list_response = client.get(f"/api/farms/{farm_id}/tasks")
    task_ids = [task["id"] for task in list_response.json()]
    assert task_ids.count(first_task_id) == 1


def test_worker_can_complete_task(client: TestClient) -> None:
    farm_id = _prepare_findings(client)
    create_member_response = client.post(
        f"/api/farms/{farm_id}/members",
        json={
            "supabase_user_id": "worker-user",
            "email": "worker@example.com",
            "role": "worker",
            "language": "en",
        },
    )
    assert create_member_response.status_code == 201

    generation_response = client.post(f"/api/farms/{farm_id}/tasks/generate")
    task_id = generation_response.json()[0]["id"]

    client.current_user["id"] = "worker-user"  # type: ignore[attr-defined]
    client.current_user["email"] = "worker@example.com"  # type: ignore[attr-defined]
    complete_response = client.post(
        f"/api/farms/{farm_id}/tasks/{task_id}/complete",
        json={"note": "done"},
    )
    assert complete_response.status_code == 200
    payload = complete_response.json()
    assert payload["task"]["status"] == "completed"
    assert payload["event"]["event_type"] == "completed"


def test_task_decision_note_creates_cow_memory(client: TestClient) -> None:
    farm_id = _prepare_findings(client)
    generation_response = client.post(f"/api/farms/{farm_id}/tasks/generate")
    task = generation_response.json()[0]

    dismiss_response = client.post(
        f"/api/farms/{farm_id}/tasks/{task['id']}/dismiss",
        json={
            "note": "Checked after milking; no action needed today.",
            "decision_reason": "monitoring",
        },
    )

    assert dismiss_response.status_code == 200
    memory_items = list(client.memory_repository.items.values())  # type: ignore[attr-defined]
    assert len(memory_items) == 1
    memory = memory_items[0]
    assert memory.cow_id == task["cow_id"]
    assert memory.memory_type.value == "farmer_decision"
    assert memory.source_type.value == "task_event"
    assert memory.stable_key.startswith(f"farmer_decision:{task['cow_id']}:")
    assert "Checked after milking" in memory.summary
    assert memory.alert_type == memory.evidence_json["alert_type"]
    assert memory.decision_type.value == "dismissed"
    assert memory.decision_reason.value == "monitoring"
    assert memory.outcome_status.value == "unknown"
    assert memory.pattern_key == f"cow:{task['cow_id']}:alert:{memory.alert_type}"


def test_task_decision_reason_without_note_creates_cow_memory(client: TestClient) -> None:
    farm_id = _prepare_findings(client)
    generation_response = client.post(f"/api/farms/{farm_id}/tasks/generate")
    task = generation_response.json()[0]

    complete_response = client.post(
        f"/api/farms/{farm_id}/tasks/{task['id']}/complete",
        json={"decision_reason": "treated_it"},
    )

    assert complete_response.status_code == 200
    memory_items = list(client.memory_repository.items.values())  # type: ignore[attr-defined]
    assert len(memory_items) == 1
    memory = memory_items[0]
    assert memory.cow_id == task["cow_id"]
    assert memory.decision_type.value == "completed"
    assert memory.decision_reason.value == "treated_it"
    assert "treated_it" in memory.summary


def test_task_decision_without_note_does_not_create_memory(client: TestClient) -> None:
    farm_id = _prepare_findings(client)
    generation_response = client.post(f"/api/farms/{farm_id}/tasks/generate")
    task_id = generation_response.json()[0]["id"]

    complete_response = client.post(f"/api/farms/{farm_id}/tasks/{task_id}/complete", json={})

    assert complete_response.status_code == 200
    assert client.memory_repository.items == {}  # type: ignore[attr-defined]


def test_repeated_cow_issue_creates_one_upserted_memory_item() -> None:
    farm_id = uuid4()
    task_repository = InMemoryTaskRepository()
    memory_repository = InMemoryFarmMemoryRepository()
    service = TaskService(task_repository, memory_repository=memory_repository)

    task_repository.findings = [
        AnalysisFindingRecord(
            farm_id=farm_id,
            cow_id="test_60017",
            rule_id="scc_risk",
            message_code="analysis.scc_risk",
            category=FindingCategory.milk_quality_risk,
            severity=FindingSeverity.urgent,
            pattern=AlertPattern.repeated,
            risk_score=85,
            actionability_score=90,
            evidence_json={"observation_date": "2026-06-01"},
        )
    ]
    first_created = asyncio.run(service.generate_tasks(farm_id))
    assert first_created
    assert memory_repository.items == {}

    task_repository.findings = [
        AnalysisFindingRecord(
            farm_id=farm_id,
            cow_id="test_60017",
            rule_id="scc_risk",
            message_code="analysis.scc_risk",
            category=FindingCategory.milk_quality_risk,
            severity=FindingSeverity.urgent,
            pattern=AlertPattern.repeated,
            risk_score=88,
            actionability_score=90,
            evidence_json={"observation_date": "2026-07-01"},
        )
    ]
    second_created = asyncio.run(service.generate_tasks(farm_id))

    assert second_created
    memory_items = list(memory_repository.items.values())
    assert len(memory_items) == 1
    memory = memory_items[0]
    assert memory.cow_id == "test_60017"
    assert memory.memory_type.value == "repeated_issue"
    assert memory.source_type.value == "task_history"
    assert memory.alert_type == "scc_risk"
    assert memory.decision_type.value == "repeated_issue"
    assert memory.pattern_key == "cow:test_60017:alert:scc_risk"
    assert memory.evidence_json["repeat_count"] == 2
    assert "2026-07-01" in memory.summary
