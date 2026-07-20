from datetime import date, datetime, timezone
from enum import Enum
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field


class TaskStatus(str, Enum):
    open = "open"
    completed = "completed"
    dismissed = "dismissed"


class TaskType(str, Enum):
    monitor = "monitor"
    review = "review"
    data_warning = "data_warning"
    urgent_action = "urgent_action"


class TaskScope(str, Enum):
    farm = "farm"
    cow = "cow"
    data = "data"


class TaskEventType(str, Enum):
    created = "created"
    completed = "completed"
    dismissed = "dismissed"
    reopened = "reopened"


class AssistantTaskRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID = Field(default_factory=uuid4)
    farm_id: UUID
    cow_id: str | None = None
    created_for_date: date
    scope: TaskScope = TaskScope.cow
    priority: str
    status: TaskStatus = TaskStatus.open
    title: str
    title_code: str | None = None
    generated_task_key: str | None = None
    recommended_action: str | None = None
    reason: str | None = None
    evidence: str | None = None
    farmer_decision: str | None = None
    source_finding_id: UUID | None = None
    task_type: TaskType = TaskType.review
    priority_score: float = 0
    evidence_json: dict[str, object] = Field(default_factory=dict)
    expanded_explanation: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class TaskEventRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID = Field(default_factory=uuid4)
    farm_id: UUID
    task_id: UUID
    actor_user_id: str | None = None
    event_type: TaskEventType
    from_status: TaskStatus | None = None
    to_status: TaskStatus | None = None
    note: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class TaskStatusUpdateResponse(BaseModel):
    task: AssistantTaskRecord
    event: TaskEventRecord
