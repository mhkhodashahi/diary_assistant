from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from backend.app.core.auth import CurrentUser, get_current_user
from backend.app.domain.farms import FarmCreate, FarmMemberCreate, FarmMemberRead, FarmRead
from backend.app.repositories.farms import FarmRepository, get_farm_repository

router = APIRouter(prefix="/farms", tags=["farms"])


@router.get("/me")
async def me(user: CurrentUser = Depends(get_current_user)) -> dict[str, str | None]:
    return {"id": user.id, "email": user.email}


@router.post("", response_model=FarmRead, status_code=status.HTTP_201_CREATED)
async def create_farm(
    payload: FarmCreate,
    user: CurrentUser = Depends(get_current_user),
    repository: FarmRepository = Depends(get_farm_repository),
) -> FarmRead:
    farm = await repository.create_farm(user.id, user.email, payload)
    return FarmRead(
        id=farm.id,
        name=farm.name,
        created_at=farm.created_at,
        current_user_role="owner",
    )


@router.get("", response_model=list[FarmRead])
async def list_farms(
    user: CurrentUser = Depends(get_current_user),
    repository: FarmRepository = Depends(get_farm_repository),
) -> list[FarmRead]:
    farms = await repository.list_farms_for_user(user.id)
    return [
        FarmRead(id=farm.id, name=farm.name, created_at=farm.created_at, current_user_role=role)
        for farm, role in farms
    ]


@router.get("/{farm_id}", response_model=FarmRead)
async def get_farm(
    farm_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    repository: FarmRepository = Depends(get_farm_repository),
) -> FarmRead:
    farm_with_role = await repository.get_farm_for_user(farm_id, user.id)
    if farm_with_role is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "farm.not_found", "message": "Farm not found."},
        )
    farm, role = farm_with_role
    return FarmRead(id=farm.id, name=farm.name, created_at=farm.created_at, current_user_role=role)


@router.get("/{farm_id}/members", response_model=list[FarmMemberRead])
async def list_members(
    farm_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    repository: FarmRepository = Depends(get_farm_repository),
) -> list[FarmMemberRead]:
    members = await repository.list_members(farm_id, user.id)
    if members is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "farm.not_found", "message": "Farm not found."},
        )
    return [FarmMemberRead.model_validate(member) for member in members]


@router.post("/{farm_id}/members", response_model=FarmMemberRead, status_code=status.HTTP_201_CREATED)
async def add_member(
    farm_id: UUID,
    payload: FarmMemberCreate,
    user: CurrentUser = Depends(get_current_user),
    repository: FarmRepository = Depends(get_farm_repository),
) -> FarmMemberRead:
    member = await repository.add_member(farm_id, user.id, payload)
    if member is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "farm.owner_required", "message": "Only farm owners can add members."},
        )
    return FarmMemberRead.model_validate(member)
