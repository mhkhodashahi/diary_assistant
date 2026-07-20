from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from backend.app.core.auth import CurrentUser, get_current_user
from backend.app.domain.farms import FarmRole
from backend.app.domain.settings import (
    FarmRuleSettingsRead,
    FarmRuleSettingsUpdate,
    FarmSettingsRead,
    FarmSettingsUpdate,
    MarginPreviewRequest,
    MarginPreviewResponse,
)
from backend.app.repositories.farms import FarmRepository, get_farm_repository
from backend.app.repositories.settings import SettingsRepository, get_settings_repository
from backend.app.services.economics import calculate_estimated_daily_margin

router = APIRouter(prefix="/farms/{farm_id}/settings", tags=["settings"])


@router.get("", response_model=FarmSettingsRead)
async def get_farm_settings(
    farm_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    farm_repository: FarmRepository = Depends(get_farm_repository),
    settings_repository: SettingsRepository = Depends(get_settings_repository),
) -> FarmSettingsRead:
    await _require_membership(farm_repository, farm_id, user.id)
    return await settings_repository.get_farm_settings(farm_id)


@router.put("", response_model=FarmSettingsRead)
async def update_farm_settings(
    farm_id: UUID,
    payload: FarmSettingsUpdate,
    user: CurrentUser = Depends(get_current_user),
    farm_repository: FarmRepository = Depends(get_farm_repository),
    settings_repository: SettingsRepository = Depends(get_settings_repository),
) -> FarmSettingsRead:
    await _require_owner(farm_repository, farm_id, user.id)
    return await settings_repository.update_farm_settings(farm_id, user.id, payload)


@router.get("/rules", response_model=FarmRuleSettingsRead)
async def get_rule_settings(
    farm_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    farm_repository: FarmRepository = Depends(get_farm_repository),
    settings_repository: SettingsRepository = Depends(get_settings_repository),
) -> FarmRuleSettingsRead:
    await _require_membership(farm_repository, farm_id, user.id)
    return await settings_repository.get_rule_settings(farm_id)


@router.put("/rules", response_model=FarmRuleSettingsRead)
async def update_rule_settings(
    farm_id: UUID,
    payload: FarmRuleSettingsUpdate,
    user: CurrentUser = Depends(get_current_user),
    farm_repository: FarmRepository = Depends(get_farm_repository),
    settings_repository: SettingsRepository = Depends(get_settings_repository),
) -> FarmRuleSettingsRead:
    await _require_owner(farm_repository, farm_id, user.id)
    return await settings_repository.update_rule_settings(farm_id, user.id, payload)


@router.post("/margin-preview", response_model=MarginPreviewResponse)
async def preview_margin(
    farm_id: UUID,
    payload: MarginPreviewRequest,
    user: CurrentUser = Depends(get_current_user),
    farm_repository: FarmRepository = Depends(get_farm_repository),
    settings_repository: SettingsRepository = Depends(get_settings_repository),
) -> MarginPreviewResponse:
    await _require_membership(farm_repository, farm_id, user.id)
    farm_settings = await settings_repository.get_farm_settings(farm_id)
    return calculate_estimated_daily_margin(farm_settings, payload)


async def _require_membership(farm_repository: FarmRepository, farm_id: UUID, user_id: str) -> FarmRole:
    farm_with_role = await farm_repository.get_farm_for_user(farm_id, user_id)
    if farm_with_role is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "farm.not_found", "message": "Farm not found."},
        )
    _, role = farm_with_role
    return role


async def _require_owner(farm_repository: FarmRepository, farm_id: UUID, user_id: str) -> None:
    role = await _require_membership(farm_repository, farm_id, user_id)
    if role != FarmRole.owner:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "farm.owner_required", "message": "Only farm owners can update settings."},
        )
