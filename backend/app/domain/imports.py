from datetime import date, datetime, timezone
from enum import Enum
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field


class SourceType(str, Enum):
    imported = "imported"
    manual = "manual"
    synthetic = "synthetic"
    assumed = "assumed"


class ImportBatchStatus(str, Enum):
    created = "created"
    processing = "processing"
    completed = "completed"
    failed = "failed"


class ImportFileStatus(str, Enum):
    created = "created"
    imported = "imported"
    failed = "failed"
    skipped = "skipped"


class ObservationUpsert(BaseModel):
    farm_id: UUID
    import_batch_id: UUID | None = None
    import_file_id: UUID | None = None
    cow_id: str = Field(min_length=1)
    observation_date: date
    lactation_number: int = Field(ge=0)
    lactation_record_number: int | None = Field(default=None, ge=0)
    days_in_milk: int = Field(ge=0)
    milk_kg: float | None = None
    ecm_kg: float | None = None
    fat_pct: float | None = None
    protein_pct: float | None = None
    fat_protein_ratio: float | None = None
    lactose_pct: float | None = None
    somatic_cell_count: int | None = None
    urea: float | None = None
    status: str | None = None
    dry: bool = False
    note: str | None = None
    source_type: SourceType = SourceType.imported
    scc_unit: str = "thousand_cells_per_ml"
    parity: int | None = Field(default=None, ge=0)
    lactation_stage: str | None = None
    ration_group: str | None = None
    feed_cost_eur: float | None = None
    medicine_cost_eur: float | None = None
    vet_cost_eur: float | None = None
    other_cost_eur: float | None = None
    discarded_milk_kg: float | None = None
    withdrawal_until: date | None = None
    data_quality_flags: list[str] = Field(default_factory=list)
    source_file: str | None = None
    source_record_key: str | None = None


class CowObservation(ObservationUpsert):
    model_config = ConfigDict(from_attributes=True)

    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ImportWarningCreate(BaseModel):
    farm_id: UUID
    import_batch_id: UUID | None = None
    import_file_id: UUID | None = None
    row_number: int | None = Field(default=None, ge=1)
    warning_code: str = Field(min_length=1)
    message: str | None = None
    details_json: dict[str, str | int | float | bool | None] = Field(default_factory=dict)


class ImportWarningRecord(ImportWarningCreate):
    model_config = ConfigDict(from_attributes=True)

    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ImportFileRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID = Field(default_factory=uuid4)
    farm_id: UUID
    import_batch_id: UUID
    source_filename: str
    detected_cow_id: str | None = None
    file_hash: str | None = None
    status: ImportFileStatus = ImportFileStatus.created
    observations_imported: int = 0
    observations_updated: int = 0
    skipped_rows: int = 0
    warnings_count: int = 0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ImportBatchRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID = Field(default_factory=uuid4)
    farm_id: UUID
    created_by_user_id: str | None = None
    status: ImportBatchStatus = ImportBatchStatus.created
    files_count: int = 0
    observations_imported: int = 0
    observations_updated: int = 0
    skipped_rows: int = 0
    warnings_count: int = 0
    report_json: dict[str, object] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: datetime | None = None


class CsvImportResponse(BaseModel):
    batch: ImportBatchRecord
    files: list[ImportFileRecord]
    warnings: list[ImportWarningRecord]
