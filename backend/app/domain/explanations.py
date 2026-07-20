from datetime import datetime, timezone
from enum import Enum
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field


class ExplanationLanguage(str, Enum):
    en = "en"
    de = "de"


class ExplanationSource(str, Enum):
    openai = "openai"
    qwen = "qwen"
    fallback = "fallback"
    cached = "cached"


class FarmStatusLabel(str, Enum):
    good = "good"
    stable = "stable"
    needs_attention = "needs_attention"
    high_workload_today = "high_workload_today"
    data_incomplete = "data_incomplete"


class FarmBriefingResponse(BaseModel):
    language: ExplanationLanguage
    source: ExplanationSource
    text: str
    status_label: FarmStatusLabel
    main_bottleneck: str | None = None
    next_action: str | None = None
    confidence_note: str
    evidence_points: list[str] = Field(default_factory=list)
    model: str | None = None
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class AssistantBriefingRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID = Field(default_factory=uuid4)
    farm_id: UUID
    language: ExplanationLanguage
    source: ExplanationSource
    text: str
    status_label: FarmStatusLabel
    main_bottleneck: str | None = None
    next_action: str | None = None
    confidence_note: str
    evidence_points: list[str] = Field(default_factory=list)
    model: str | None = None
    context_json: dict[str, object] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    def to_response(self) -> FarmBriefingResponse:
        return FarmBriefingResponse(
            language=self.language,
            source=self.source,
            text=self.text,
            status_label=self.status_label,
            main_bottleneck=self.main_bottleneck,
            next_action=self.next_action,
            confidence_note=self.confidence_note,
            evidence_points=self.evidence_points,
            model=self.model,
            generated_at=self.created_at,
        )


class CowSummaryResponse(BaseModel):
    farm_id: UUID
    cow_id: str
    language: ExplanationLanguage
    source: ExplanationSource
    text: str
    evidence_hash: str
    model: str | None = None
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class AssistantCowSummaryRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID = Field(default_factory=uuid4)
    farm_id: UUID
    cow_id: str
    language: ExplanationLanguage
    source: ExplanationSource
    text: str
    evidence_hash: str
    model: str | None = None
    context_json: dict[str, object] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    def to_response(self) -> CowSummaryResponse:
        return CowSummaryResponse(
            farm_id=self.farm_id,
            cow_id=self.cow_id,
            language=self.language,
            source=self.source,
            text=self.text,
            evidence_hash=self.evidence_hash,
            model=self.model,
            generated_at=self.created_at,
        )


class TaskExplanationResponse(BaseModel):
    task_id: UUID
    language: ExplanationLanguage
    source: ExplanationSource
    text: str
    model: str | None = None
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
