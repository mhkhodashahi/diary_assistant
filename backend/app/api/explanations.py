from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status

from backend.app.api.settings import _require_membership
from backend.app.core.auth import CurrentUser, get_current_user
from backend.app.core.config import Settings, get_settings
from backend.app.domain.explanations import CowSummaryResponse, ExplanationLanguage, FarmBriefingResponse, TaskExplanationResponse
from backend.app.repositories.analysis import AnalysisRepository, get_analysis_repository
from backend.app.repositories.explanations import ExplanationRepository, get_explanation_repository
from backend.app.repositories.farms import FarmRepository, get_farm_repository
from backend.app.repositories.memory import FarmMemoryRepository, get_farm_memory_repository
from backend.app.repositories.settings import SettingsRepository, get_settings_repository
from backend.app.repositories.tasks import TaskRepository, get_task_repository
from backend.app.services.explanations import ExplanationService

router = APIRouter(prefix="/farms/{farm_id}/assistant", tags=["assistant"])


def get_explanation_service(
    analysis_repository: AnalysisRepository = Depends(get_analysis_repository),
    settings_repository: SettingsRepository = Depends(get_settings_repository),
    task_repository: TaskRepository = Depends(get_task_repository),
    explanation_repository: ExplanationRepository = Depends(get_explanation_repository),
    memory_repository: FarmMemoryRepository = Depends(get_farm_memory_repository),
    settings: Settings = Depends(get_settings),
) -> ExplanationService:
    return ExplanationService(
        analysis_repository,
        settings_repository,
        task_repository,
        explanation_repository,
        settings,
        memory_repository=memory_repository,
    )


@router.get("/briefing", response_model=FarmBriefingResponse)
async def get_farm_briefing(
    farm_id: UUID,
    language: ExplanationLanguage = Query(default=ExplanationLanguage.en),
    user: CurrentUser = Depends(get_current_user),
    farm_repository: FarmRepository = Depends(get_farm_repository),
    service: ExplanationService = Depends(get_explanation_service),
) -> FarmBriefingResponse:
    await _require_membership(farm_repository, farm_id, user.id)
    return await service.generate_briefing(farm_id, language=language)


@router.get("/briefing/latest", response_model=FarmBriefingResponse | None)
async def get_latest_farm_briefing(
    farm_id: UUID,
    language: ExplanationLanguage = Query(default=ExplanationLanguage.en),
    user: CurrentUser = Depends(get_current_user),
    farm_repository: FarmRepository = Depends(get_farm_repository),
    service: ExplanationService = Depends(get_explanation_service),
) -> FarmBriefingResponse | None:
    await _require_membership(farm_repository, farm_id, user.id)
    return await service.get_latest_briefing(farm_id, language=language)


@router.post("/briefing", response_model=FarmBriefingResponse)
async def generate_farm_briefing(
    farm_id: UUID,
    language: ExplanationLanguage = Query(default=ExplanationLanguage.en),
    user: CurrentUser = Depends(get_current_user),
    farm_repository: FarmRepository = Depends(get_farm_repository),
    service: ExplanationService = Depends(get_explanation_service),
) -> FarmBriefingResponse:
    await _require_membership(farm_repository, farm_id, user.id)
    return await service.generate_briefing(farm_id, language=language)


@router.post("/tasks/{task_id}/explanation", response_model=TaskExplanationResponse)
async def explain_task(
    farm_id: UUID,
    task_id: UUID,
    language: ExplanationLanguage = Query(default=ExplanationLanguage.en),
    user: CurrentUser = Depends(get_current_user),
    farm_repository: FarmRepository = Depends(get_farm_repository),
    service: ExplanationService = Depends(get_explanation_service),
) -> TaskExplanationResponse:
    await _require_membership(farm_repository, farm_id, user.id)
    response = await service.explain_task(farm_id, task_id, language=language)
    if response is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "task.not_found", "message": "Task not found."},
        )
    return response


@router.post("/cows/{cow_id}/summary", response_model=CowSummaryResponse)
async def summarize_cow(
    farm_id: UUID,
    cow_id: str,
    language: ExplanationLanguage = Query(default=ExplanationLanguage.en),
    user: CurrentUser = Depends(get_current_user),
    farm_repository: FarmRepository = Depends(get_farm_repository),
    service: ExplanationService = Depends(get_explanation_service),
) -> CowSummaryResponse:
    await _require_membership(farm_repository, farm_id, user.id)
    response = await service.summarize_cow(farm_id, cow_id, language=language)
    if response is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "analysis.cow_not_found", "message": "No analysis metrics found for this cow."},
        )
    return response
