from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from backend.app.api.settings import _require_membership
from backend.app.core.auth import CurrentUser, get_current_user
from backend.app.domain.memory import FarmDecisionReason, FarmMemoryOutcomeStatus
from backend.app.domain.tasks import AssistantTaskRecord, TaskStatus, TaskStatusUpdateResponse
from backend.app.repositories.farms import FarmRepository, get_farm_repository
from backend.app.repositories.memory import FarmMemoryRepository, get_farm_memory_repository
from backend.app.repositories.tasks import TaskRepository, get_task_repository
from backend.app.services.tasks import TaskService

router = APIRouter(prefix="/farms/{farm_id}/tasks", tags=["tasks"])


class TaskDecisionRequest(BaseModel):
    note: str | None = None
    decision_reason: FarmDecisionReason | None = None
    outcome_status: FarmMemoryOutcomeStatus | None = None


@router.get("", response_model=list[AssistantTaskRecord])
async def list_tasks(
    farm_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    farm_repository: FarmRepository = Depends(get_farm_repository),
    task_repository: TaskRepository = Depends(get_task_repository),
    memory_repository: FarmMemoryRepository = Depends(get_farm_memory_repository),
) -> list[AssistantTaskRecord]:
    await _require_membership(farm_repository, farm_id, user.id)
    service = TaskService(task_repository, memory_repository=memory_repository)
    return await service.list_all_tasks(farm_id)


@router.post("/generate", response_model=list[AssistantTaskRecord], status_code=status.HTTP_201_CREATED)
async def generate_tasks(
    farm_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    farm_repository: FarmRepository = Depends(get_farm_repository),
    task_repository: TaskRepository = Depends(get_task_repository),
    memory_repository: FarmMemoryRepository = Depends(get_farm_memory_repository),
) -> list[AssistantTaskRecord]:
    await _require_membership(farm_repository, farm_id, user.id)
    service = TaskService(task_repository, memory_repository=memory_repository)
    return await service.generate_tasks(farm_id)


@router.post("/{task_id}/complete", response_model=TaskStatusUpdateResponse)
async def complete_task(
    farm_id: UUID,
    task_id: UUID,
    payload: TaskDecisionRequest,
    user: CurrentUser = Depends(get_current_user),
    farm_repository: FarmRepository = Depends(get_farm_repository),
    task_repository: TaskRepository = Depends(get_task_repository),
    memory_repository: FarmMemoryRepository = Depends(get_farm_memory_repository),
) -> TaskStatusUpdateResponse:
    await _require_membership(farm_repository, farm_id, user.id)
    service = TaskService(task_repository, memory_repository=memory_repository)
    response = await service.update_status(
        farm_id,
        task_id,
        actor_user_id=user.id,
        status=TaskStatus.completed,
        note=payload.note,
        decision_reason=payload.decision_reason,
        outcome_status=payload.outcome_status,
    )
    if response is None:
        raise HTTPException(status_code=404, detail={"code": "task.not_found", "message": "Task not found."})
    return response


@router.post("/{task_id}/dismiss", response_model=TaskStatusUpdateResponse)
async def dismiss_task(
    farm_id: UUID,
    task_id: UUID,
    payload: TaskDecisionRequest,
    user: CurrentUser = Depends(get_current_user),
    farm_repository: FarmRepository = Depends(get_farm_repository),
    task_repository: TaskRepository = Depends(get_task_repository),
    memory_repository: FarmMemoryRepository = Depends(get_farm_memory_repository),
) -> TaskStatusUpdateResponse:
    await _require_membership(farm_repository, farm_id, user.id)
    service = TaskService(task_repository, memory_repository=memory_repository)
    response = await service.update_status(
        farm_id,
        task_id,
        actor_user_id=user.id,
        status=TaskStatus.dismissed,
        note=payload.note,
        decision_reason=payload.decision_reason,
        outcome_status=payload.outcome_status,
    )
    if response is None:
        raise HTTPException(status_code=404, detail={"code": "task.not_found", "message": "Task not found."})
    return response
