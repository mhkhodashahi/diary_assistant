from datetime import datetime, timezone
from enum import Enum
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field


class FarmRole(str, Enum):
    owner = "owner"
    worker = "worker"


class FarmCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class FarmRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    created_at: datetime
    current_user_role: FarmRole


class FarmMemberCreate(BaseModel):
    supabase_user_id: str = Field(min_length=1)
    email: str | None = Field(default=None, max_length=320)
    role: FarmRole = FarmRole.worker
    language: str = Field(default="en", pattern="^(en|de)$")


class FarmMemberRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    farm_id: UUID
    supabase_user_id: str
    email: str | None
    role: FarmRole
    language: str
    created_at: datetime


class Farm(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    id: UUID = Field(default_factory=uuid4)
    name: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class FarmMember(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    farm_id: UUID
    supabase_user_id: str
    email: str | None = None
    role: FarmRole
    language: str = "en"
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
