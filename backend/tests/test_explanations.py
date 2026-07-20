import asyncio
from pathlib import Path
from uuid import UUID

from fastapi.testclient import TestClient

from backend.app.api.explanations import get_explanation_service
from backend.app.core.auth import CurrentUser, get_current_user
from backend.app.core.config import Settings
from backend.app.domain.explanations import ExplanationLanguage, ExplanationSource
from backend.app.domain.memory import (
    FarmDecisionReason,
    FarmDecisionType,
    FarmMemoryItemRecord,
    FarmMemoryOutcomeStatus,
    FarmMemoryScope,
    FarmMemorySourceType,
    FarmMemoryType,
)
from backend.app.main import create_app
from backend.app.repositories.analysis import InMemoryAnalysisRepository, get_analysis_repository
from backend.app.repositories.explanations import InMemoryExplanationRepository, get_explanation_repository
from backend.app.repositories.farms import InMemoryFarmRepository, get_farm_repository
from backend.app.repositories.imports import InMemoryImportRepository, get_import_repository
from backend.app.repositories.memory import InMemoryFarmMemoryRepository, get_farm_memory_repository
from backend.app.repositories.settings import InMemorySettingsRepository, get_settings_repository
from backend.app.repositories.tasks import InMemoryTaskRepository, get_task_repository
from backend.app.services.explanations import ExplanationService
from backend.app.services.tasks import TaskService


CSV_TEST_105717_PATH = Path(__file__).resolve().parents[2] / "data" / "csv" / "test_105717.csv"


def _settings(**updates: object) -> Settings:
    payload = {
        "app_name": "Farm AI Assistant",
        "supabase_url": "https://example.supabase.co",
        "supabase_publishable_key": "publishable",
        "supabase_secret_key": "secret",
        "openai_api_key": "",
        "openai_model": "gpt-5.5",
        "QWEN_API_KEY": "",
        "QWEN_MODEL": "qwen-plus",
        "QWEN_BASE_URL": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
    }
    payload.update(updates)
    return Settings.model_validate(payload)


def _build_test_client() -> tuple[
    TestClient,
    InMemoryAnalysisRepository,
    InMemoryTaskRepository,
    InMemoryExplanationRepository,
    InMemoryFarmMemoryRepository,
]:
    app = create_app()
    farm_repository = InMemoryFarmRepository()
    import_repository = InMemoryImportRepository()
    analysis_repository = InMemoryAnalysisRepository(import_repository)
    settings_repository = InMemorySettingsRepository()
    task_repository = InMemoryTaskRepository()
    explanation_repository = InMemoryExplanationRepository()
    memory_repository = InMemoryFarmMemoryRepository()

    async def fake_user() -> CurrentUser:
        return CurrentUser(id="owner-user", email="owner@example.com", claims={})

    app.dependency_overrides[get_current_user] = fake_user
    app.dependency_overrides[get_farm_repository] = lambda: farm_repository
    app.dependency_overrides[get_import_repository] = lambda: import_repository
    app.dependency_overrides[get_analysis_repository] = lambda: analysis_repository
    app.dependency_overrides[get_settings_repository] = lambda: settings_repository
    app.dependency_overrides[get_task_repository] = lambda: task_repository
    app.dependency_overrides[get_explanation_repository] = lambda: explanation_repository
    app.dependency_overrides[get_farm_memory_repository] = lambda: memory_repository

    client = TestClient(app)
    client.task_repository = task_repository  # type: ignore[attr-defined]
    client.analysis_repository = analysis_repository  # type: ignore[attr-defined]
    return client, analysis_repository, task_repository, explanation_repository, memory_repository


def _prepare_context(client: TestClient, task_repository: InMemoryTaskRepository) -> str:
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
    task_repository.findings = list(client.analysis_repository.findings)  # type: ignore[attr-defined]
    return farm_id


def test_briefing_endpoint_falls_back_without_openai_key() -> None:
    client, analysis_repository, task_repository, explanation_repository, memory_repository = _build_test_client()

    def service_factory() -> ExplanationService:
        return ExplanationService(
            analysis_repository,
            InMemorySettingsRepository(),
            task_repository,
            explanation_repository,
            _settings(openai_api_key=""),
            memory_repository=memory_repository,
        )

    client.app.dependency_overrides[get_explanation_service] = service_factory  # type: ignore[attr-defined]

    with client:
        farm_id = _prepare_context(client, task_repository)
        asyncio.run(TaskService(task_repository).generate_tasks(task_repository.findings[0].farm_id))

        response = client.post(f"/api/farms/{farm_id}/assistant/briefing", params={"language": "en"})
        assert response.status_code == 200
        payload = response.json()
        assert payload["source"] == ExplanationSource.fallback.value
        assert payload["language"] == ExplanationLanguage.en.value
        assert payload["text"]
        assert payload["status_label"] in {"good", "stable", "needs_attention", "high_workload_today"}
        assert payload["next_action"]
        assert payload["confidence_note"]
        assert payload["evidence_points"]
        latest = client.get(f"/api/farms/{farm_id}/assistant/briefing/latest", params={"language": "en"})
        assert latest.status_code == 200
        assert latest.json()["text"] == payload["text"]


def test_briefing_endpoint_returns_structured_farm_opinion() -> None:
    client, analysis_repository, task_repository, explanation_repository, memory_repository = _build_test_client()

    with client:
        farm_id = _prepare_context(client, task_repository)
        created = asyncio.run(TaskService(task_repository).generate_tasks(task_repository.findings[0].farm_id))
        settings = _settings()
        settings.openai_api_key = "test-key"

        def service_factory() -> ExplanationService:
            return ExplanationService(
                analysis_repository,
                InMemorySettingsRepository(),
                task_repository,
                explanation_repository,
                settings,
                memory_repository=memory_repository,
                prompt_runner=lambda prompt, model: "The farm needs attention today because rules found urgent work.",
            )

        client.app.dependency_overrides[get_explanation_service] = service_factory  # type: ignore[attr-defined]

        response = client.post(f"/api/farms/{farm_id}/assistant/briefing", params={"language": "en"})
        assert response.status_code == 200
        payload = response.json()
        assert payload["source"] == ExplanationSource.openai.value
        assert payload["text"] == "The farm needs attention today because rules found urgent work."
        assert payload["status_label"] in {"needs_attention", "high_workload_today"}
        assert payload["main_bottleneck"]
        assert payload["next_action"] in {task.title for task in created}
        assert "cows analyzed" in payload["evidence_points"][0]
        assert len(explanation_repository.briefings) == 1


def test_briefing_endpoint_prefers_qwen_when_configured() -> None:
    client, analysis_repository, task_repository, explanation_repository, memory_repository = _build_test_client()

    with client:
        farm_id = _prepare_context(client, task_repository)
        asyncio.run(TaskService(task_repository).generate_tasks(task_repository.findings[0].farm_id))
        settings = _settings()
        settings.qwen_api_key = "test-qwen-key"
        settings.qwen_model = "qwen-plus"

        def service_factory() -> ExplanationService:
            return ExplanationService(
                analysis_repository,
                InMemorySettingsRepository(),
                task_repository,
                explanation_repository,
                settings,
                memory_repository=memory_repository,
                prompt_runner=lambda prompt, model: f"{model}: Review the deterministic morning plan before acting.",
            )

        client.app.dependency_overrides[get_explanation_service] = service_factory  # type: ignore[attr-defined]

        response = client.post(f"/api/farms/{farm_id}/assistant/briefing", params={"language": "en"})
        assert response.status_code == 200
        payload = response.json()
        assert payload["source"] == ExplanationSource.qwen.value
        assert payload["model"] == "qwen-plus"
        assert payload["text"] == "qwen-plus: Review the deterministic morning plan before acting."


def test_briefing_prompt_includes_dynamic_farm_memory() -> None:
    client, analysis_repository, task_repository, explanation_repository, memory_repository = _build_test_client()
    prompts: list[str] = []

    with client:
        farm_id = _prepare_context(client, task_repository)
        asyncio.run(TaskService(task_repository).generate_tasks(task_repository.findings[0].farm_id))
        asyncio.run(
            memory_repository.upsert_memory_item(
                FarmMemoryItemRecord(
                    farm_id=UUID(farm_id),
                    scope=FarmMemoryScope.cow,
                    cow_id="test_105717",
                    memory_type=FarmMemoryType.farmer_decision,
                    title="Farmer decision: Udder-health alert",
                    summary="Farmer dismissed a previous udder-health task because the cow was checked yesterday.",
                    evidence_json={"note": "checked yesterday"},
                    source_type=FarmMemorySourceType.task_event,
                    stable_key="farmer_decision:test_105717:udder_health_alert",
                    importance=90,
                )
            )
        )
        settings = _settings()
        settings.qwen_api_key = "test-qwen-key"

        def runner(prompt: str, model: str) -> str:
            prompts.append(prompt)
            return "Use the saved decision memory before planning today's work."

        service = ExplanationService(
            analysis_repository,
            InMemorySettingsRepository(),
            task_repository,
            explanation_repository,
            settings,
            prompt_runner=runner,
            memory_repository=memory_repository,
        )

        response = asyncio.run(service.generate_briefing(UUID(farm_id), language=ExplanationLanguage.en))
        assert response.source == ExplanationSource.qwen
        assert "farm_memory" in prompts[0]
        assert "checked yesterday" in prompts[0]


def test_briefing_prompt_includes_deterministic_pattern_matches() -> None:
    client, analysis_repository, task_repository, explanation_repository, memory_repository = _build_test_client()
    prompts: list[str] = []

    with client:
        farm_id = _prepare_context(client, task_repository)
        created = asyncio.run(TaskService(task_repository).generate_tasks(task_repository.findings[0].farm_id))
        task = created[0]
        asyncio.run(
            memory_repository.upsert_memory_item(
                FarmMemoryItemRecord(
                    farm_id=UUID(farm_id),
                    scope=FarmMemoryScope.cow,
                    cow_id=task.cow_id,
                    memory_type=FarmMemoryType.farmer_decision,
                    title="Farmer decision: Udder-health alert",
                    summary="Farmer completed this udder-health alert after treatment.",
                    evidence_json={"note": "treated after milking"},
                    source_type=FarmMemorySourceType.task_event,
                    stable_key=f"farmer_decision:{task.cow_id}:udder_health_alert",
                    alert_type=str(task.evidence_json["rule_id"]),
                    decision_type=FarmDecisionType.completed,
                    decision_reason=FarmDecisionReason.treated_it,
                    outcome_status=FarmMemoryOutcomeStatus.improved,
                    pattern_key=f"cow:{task.cow_id}:alert:{task.evidence_json['rule_id']}",
                    importance=95,
                )
            )
        )
        settings = _settings()
        settings.qwen_api_key = "test-qwen-key"

        def runner(prompt: str, model: str) -> str:
            prompts.append(prompt)
            return "Use deterministic pattern context cautiously."

        service = ExplanationService(
            analysis_repository,
            InMemorySettingsRepository(),
            task_repository,
            explanation_repository,
            settings,
            prompt_runner=runner,
            memory_repository=memory_repository,
        )

        response = asyncio.run(service.generate_briefing(UUID(farm_id), language=ExplanationLanguage.en))
        assert response.source == ExplanationSource.qwen
        assert "pattern_matches" in prompts[0]
        assert "same_cow_alert" in prompts[0]
        assert "treated_it" in prompts[0]


def test_task_explanation_uses_prompt_runner() -> None:
    client, analysis_repository, task_repository, explanation_repository, memory_repository = _build_test_client()

    with client:
        _prepare_context(client, task_repository)
        created = asyncio.run(TaskService(task_repository).generate_tasks(task_repository.findings[0].farm_id))
        settings = _settings()
        settings.openai_api_key = "test-key"
        service = ExplanationService(
            analysis_repository,
            InMemorySettingsRepository(),
            task_repository,
            explanation_repository,
            settings,
            memory_repository=memory_repository,
            prompt_runner=lambda prompt, model: "Short explanation from OpenAI.",
        )

        response = asyncio.run(
            service.explain_task(
                task_repository.findings[0].farm_id,
                created[0].id,
                language=ExplanationLanguage.en,
            )
        )
        assert response is not None
        assert response.source == ExplanationSource.openai
        assert response.text == "Short explanation from OpenAI."
        task = asyncio.run(task_repository.get_task(task_repository.findings[0].farm_id, created[0].id))
        assert task is not None
        assert task.expanded_explanation == "Short explanation from OpenAI."

        cached = asyncio.run(
            service.explain_task(
                task_repository.findings[0].farm_id,
                created[0].id,
                language=ExplanationLanguage.en,
            )
        )
        assert cached is not None
        assert cached.source == ExplanationSource.cached
        assert cached.text == "Short explanation from OpenAI."


def test_cow_summary_uses_prompt_runner_and_cached_evidence_hash() -> None:
    client, analysis_repository, task_repository, explanation_repository, memory_repository = _build_test_client()
    calls: list[str] = []

    with client:
        farm_id = _prepare_context(client, task_repository)
        settings = _settings()
        settings.openai_api_key = "test-key"

        def runner(prompt: str, model: str) -> str:
            calls.append(prompt)
            return (
                "Cow test_105717 is below expected milk today. "
                "Based on estimated daily margin, this cow is losing money. "
                "The main evidence is low milk with medium confidence. "
                "Next action: review the cow evidence before acting."
            )

        service = ExplanationService(
            analysis_repository,
            InMemorySettingsRepository(),
            task_repository,
            explanation_repository,
            settings,
            memory_repository=memory_repository,
            prompt_runner=runner,
        )

        first = asyncio.run(service.summarize_cow(UUID(farm_id), "test_105717", language=ExplanationLanguage.en))
        assert first is not None
        assert first.source == ExplanationSource.openai
        assert "losing money" in first.text
        assert len(calls) == 1

        second = asyncio.run(service.summarize_cow(UUID(farm_id), "test_105717", language=ExplanationLanguage.en))
        assert second is not None
        assert second.source == ExplanationSource.cached
        assert second.text == first.text
        assert second.evidence_hash == first.evidence_hash
        assert len(calls) == 1


def test_cow_summary_endpoint_falls_back_without_openai_key() -> None:
    client, analysis_repository, task_repository, explanation_repository, memory_repository = _build_test_client()

    def service_factory() -> ExplanationService:
        return ExplanationService(
            analysis_repository,
            InMemorySettingsRepository(),
            task_repository,
            explanation_repository,
            _settings(openai_api_key=""),
            memory_repository=memory_repository,
        )

    client.app.dependency_overrides[get_explanation_service] = service_factory  # type: ignore[attr-defined]

    with client:
        farm_id = _prepare_context(client, task_repository)
        response = client.post(f"/api/farms/{farm_id}/assistant/cows/test_105717/summary", params={"language": "en"})
        assert response.status_code == 200
        payload = response.json()
        assert payload["source"] == ExplanationSource.fallback.value
        assert payload["cow_id"] == "test_105717"
        assert "estimated daily margin" in payload["text"]
