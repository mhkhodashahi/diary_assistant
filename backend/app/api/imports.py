from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from backend.app.core.auth import CurrentUser, get_current_user
from backend.app.domain.imports import CsvImportResponse
from backend.app.repositories.analysis import AnalysisRepository, get_analysis_repository
from backend.app.repositories.farms import FarmRepository, get_farm_repository
from backend.app.repositories.imports import ImportRepository, get_import_repository
from backend.app.repositories.memory import FarmMemoryRepository, get_farm_memory_repository
from backend.app.repositories.settings import SettingsRepository, get_settings_repository
from backend.app.repositories.tasks import TaskRepository, get_task_repository
from backend.app.services.analysis import FarmAnalysisService
from backend.app.services.imports import CsvImportService
from backend.app.services.tasks import TaskService

router = APIRouter(prefix="/farms/{farm_id}/imports", tags=["imports"])


async def _refresh_analysis_and_tasks_after_import(
    farm_id: UUID,
    analysis_repository: AnalysisRepository,
    settings_repository: SettingsRepository,
    task_repository: TaskRepository,
    memory_repository: FarmMemoryRepository,
) -> None:
    try:
        await FarmAnalysisService(analysis_repository, settings_repository).run_analysis(farm_id)
    except Exception as exc:
        raise RuntimeError(
            f"CSV import succeeded, but analysis refresh failed for farm {farm_id}: {exc}"
        ) from exc
    try:
        await TaskService(task_repository, memory_repository=memory_repository).generate_tasks(farm_id)
    except Exception as exc:
        raise RuntimeError(
            f"CSV import analysis succeeded, but task generation failed for farm {farm_id}: {exc}"
        ) from exc


@router.post("/csv", response_model=CsvImportResponse, status_code=status.HTTP_201_CREATED)
async def import_csv_files(
    farm_id: UUID,
    files: list[UploadFile] = File(...),
    user: CurrentUser = Depends(get_current_user),
    farm_repository: FarmRepository = Depends(get_farm_repository),
    import_repository: ImportRepository = Depends(get_import_repository),
    analysis_repository: AnalysisRepository = Depends(get_analysis_repository),
    settings_repository: SettingsRepository = Depends(get_settings_repository),
    task_repository: TaskRepository = Depends(get_task_repository),
    memory_repository: FarmMemoryRepository = Depends(get_farm_memory_repository),
) -> CsvImportResponse:
    farm_with_role = await farm_repository.get_farm_for_user(farm_id, user.id)
    if farm_with_role is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "farm.not_found", "message": "Farm not found."},
        )
    if not files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "import.files_required", "message": "At least one CSV file is required."},
        )

    service = CsvImportService(import_repository)
    response = await service.import_files(farm_id=farm_id, user_id=user.id, files=files)
    if response.batch.observations_imported or response.batch.observations_updated:
        await _refresh_analysis_and_tasks_after_import(
            farm_id,
            analysis_repository,
            settings_repository,
            task_repository,
            memory_repository,
        )
    return response
