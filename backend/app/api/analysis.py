from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from backend.app.api.settings import _require_membership
from backend.app.core.auth import CurrentUser, get_current_user
from backend.app.domain.analysis import CowAnalysisResponse, FarmAnalysisResponse, WeeklyRoiSummary
from backend.app.repositories.analysis import AnalysisRepository, get_analysis_repository
from backend.app.repositories.farms import FarmRepository, get_farm_repository
from backend.app.repositories.settings import SettingsRepository, get_settings_repository
from backend.app.repositories.tasks import TaskRepository, get_task_repository
from backend.app.services.analysis import FarmAnalysisService

router = APIRouter(prefix="/farms/{farm_id}/analysis", tags=["analysis"])


@router.get("/latest", response_model=FarmAnalysisResponse)
async def get_latest_farm_analysis(
    farm_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    farm_repository: FarmRepository = Depends(get_farm_repository),
    analysis_repository: AnalysisRepository = Depends(get_analysis_repository),
    settings_repository: SettingsRepository = Depends(get_settings_repository),
) -> FarmAnalysisResponse:
    await _require_membership(farm_repository, farm_id, user.id)
    service = FarmAnalysisService(analysis_repository, settings_repository)
    return await service.get_latest_analysis(farm_id)


@router.post("/run", response_model=FarmAnalysisResponse)
async def run_farm_analysis(
    farm_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    farm_repository: FarmRepository = Depends(get_farm_repository),
    analysis_repository: AnalysisRepository = Depends(get_analysis_repository),
    settings_repository: SettingsRepository = Depends(get_settings_repository),
) -> FarmAnalysisResponse:
    await _require_membership(farm_repository, farm_id, user.id)
    service = FarmAnalysisService(analysis_repository, settings_repository)
    return await service.run_analysis(farm_id)


@router.get("/weekly-roi", response_model=WeeklyRoiSummary)
async def get_weekly_roi_summary(
    farm_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    farm_repository: FarmRepository = Depends(get_farm_repository),
    analysis_repository: AnalysisRepository = Depends(get_analysis_repository),
    settings_repository: SettingsRepository = Depends(get_settings_repository),
    task_repository: TaskRepository = Depends(get_task_repository),
) -> WeeklyRoiSummary:
    await _require_membership(farm_repository, farm_id, user.id)
    service = FarmAnalysisService(analysis_repository, settings_repository)
    tasks = await task_repository.list_tasks(farm_id)
    return await service.build_weekly_roi_summary(farm_id, tasks)


@router.get("/cows/{cow_id}", response_model=CowAnalysisResponse)
async def get_cow_analysis(
    farm_id: UUID,
    cow_id: str,
    user: CurrentUser = Depends(get_current_user),
    farm_repository: FarmRepository = Depends(get_farm_repository),
    analysis_repository: AnalysisRepository = Depends(get_analysis_repository),
    settings_repository: SettingsRepository = Depends(get_settings_repository),
) -> CowAnalysisResponse:
    await _require_membership(farm_repository, farm_id, user.id)
    service = FarmAnalysisService(analysis_repository, settings_repository)
    response = await service.analyze_cow(farm_id, cow_id)
    if response.latest_observation_date is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "analysis.cow_not_found", "message": "No observations found for this cow."},
        )
    return response
