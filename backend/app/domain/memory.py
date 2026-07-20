from datetime import datetime, timezone
from enum import Enum
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator


class FarmMemoryScope(str, Enum):
    farm = "farm"
    cow = "cow"


class FarmMemoryType(str, Enum):
    farmer_decision = "farmer_decision"
    repeated_issue = "repeated_issue"
    recurring_bottleneck = "recurring_bottleneck"
    preference = "preference"


class FarmMemorySourceType(str, Enum):
    task_event = "task_event"
    task_history = "task_history"
    analysis_pattern = "analysis_pattern"
    briefing_history = "briefing_history"
    manual = "manual"


class FarmMemoryStatus(str, Enum):
    active = "active"
    archived = "archived"


class FarmDecisionType(str, Enum):
    completed = "completed"
    dismissed = "dismissed"
    repeated_issue = "repeated_issue"


class FarmDecisionReason(str, Enum):
    resolved_on_own = "resolved_on_own"
    treated_it = "treated_it"
    monitoring = "monitoring"
    data_issue = "data_issue"
    not_relevant = "not_relevant"
    other = "other"


class FarmMemoryOutcomeStatus(str, Enum):
    unknown = "unknown"
    improved = "improved"
    unchanged = "unchanged"
    worsened = "worsened"
    resolved = "resolved"


class FarmMemoryItemRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID = Field(default_factory=uuid4)
    farm_id: UUID
    scope: FarmMemoryScope
    cow_id: str | None = None
    memory_type: FarmMemoryType
    title: str
    summary: str
    evidence_json: dict[str, object] = Field(default_factory=dict)
    source_type: FarmMemorySourceType
    source_id: UUID | None = None
    stable_key: str
    alert_type: str | None = None
    decision_type: FarmDecisionType | None = None
    decision_reason: FarmDecisionReason | None = None
    outcome_status: FarmMemoryOutcomeStatus = FarmMemoryOutcomeStatus.unknown
    pattern_key: str | None = None
    lactation_stage: str | None = None
    importance: int = Field(default=50, ge=1, le=100)
    status: FarmMemoryStatus = FarmMemoryStatus.active
    last_seen_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @model_validator(mode="after")
    def cow_scope_requires_cow_id(self) -> "FarmMemoryItemRecord":
        if self.scope == FarmMemoryScope.cow and not self.cow_id:
            raise ValueError("cow_id is required for cow memory.")
        if self.scope == FarmMemoryScope.farm and self.cow_id:
            raise ValueError("cow_id must be empty for farm memory.")
        return self


class FarmMemoryPatternMatch(BaseModel):
    task_id: UUID
    cow_id: str | None = None
    alert_type: str
    match_type: str
    summary: str
    decision_reason: FarmDecisionReason | None = None
    outcome_status: FarmMemoryOutcomeStatus = FarmMemoryOutcomeStatus.unknown
    matched_memory_ids: list[UUID] = Field(default_factory=list)
    score: float = 0
    evidence_json: dict[str, object] = Field(default_factory=dict)
