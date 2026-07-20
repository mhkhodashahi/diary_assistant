import csv
import hashlib
import io
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from uuid import UUID

from fastapi import UploadFile

from backend.app.domain.imports import (
    CsvImportResponse,
    ImportBatchStatus,
    ImportFileRecord,
    ImportFileStatus,
    ImportWarningCreate,
    ImportWarningRecord,
    ObservationUpsert,
)
from backend.app.repositories.imports import ImportRepository


LACTATION_MARKER_RE = re.compile(r"Lakt\.\s*:\s*(\d+)\s*\((\d+)\)")


@dataclass
class ParsedCsvFile:
    detected_cow_id: str | None
    observations: list[ObservationUpsert]
    warnings: list[ImportWarningCreate]
    skipped_rows: int


class CowIdDetector:
    def detect(self, filename: str) -> str | None:
        stem = Path(filename).stem
        if re.fullmatch(r"test_[A-Za-z0-9_-]+", stem):
            return stem
        matches = re.findall(r"\d+", stem)
        return matches[-1] if matches else None


class LactationContextParser:
    def parse(self, row: list[str]) -> tuple[int, int] | None:
        for value in row:
            match = LACTATION_MARKER_RE.search(value)
            if match:
                return int(match.group(1)), int(match.group(2))
        return None


class ObservationRowParser:
    def parse(
        self,
        row: list[str],
        *,
        cow_id: str | None,
        filename: str,
        lactation_number: int,
        lactation_record_number: int | None,
    ) -> ObservationUpsert | None:
        date_text = self._value(row, 1)
        days_in_milk_text = self._value(row, 2)
        status_text = self._value(row, 11)
        dry_marker = self._value(row, 12)
        note_text = self._value(row, 14)

        if not date_text or not days_in_milk_text:
            return None

        observation_date = date.fromisoformat(date_text.split(" ")[0])
        days_in_milk = int(float(days_in_milk_text))
        milk_kg = self._float_or_none(self._value(row, 3))
        ecm_kg = self._float_or_none(self._value(row, 4))
        fat_pct = self._float_or_none(self._value(row, 5))
        protein_pct = self._float_or_none(self._value(row, 6))
        fat_protein_ratio = self._float_or_none(self._value(row, 7))
        lactose_pct = self._float_or_none(self._value(row, 8))
        somatic_cell_count = self._int_or_none(self._value(row, 9))
        urea = self._float_or_none(self._value(row, 10))
        status = status_text or None

        has_measurement = any(
            value is not None
            for value in (milk_kg, ecm_kg, fat_pct, protein_pct, fat_protein_ratio, lactose_pct)
        )
        dry = bool(dry_marker) or status in {"1", "2"}
        if not has_measurement or (milk_kg == 0 and ecm_kg is None and dry):
            return None

        data_quality_flags: list[str] = []
        if lactose_pct in (None, 0.0):
            lactose_pct = None
            data_quality_flags.append("missing_lactose_pct")
        if somatic_cell_count in (None, 0):
            somatic_cell_count = None
            data_quality_flags.append("missing_somatic_cell_count")
        if urea in (None, 0.0):
            urea = None
            data_quality_flags.append("missing_urea")
        if milk_kg is None:
            data_quality_flags.append("missing_milk_kg")

        source_record_key = (
            f"{cow_id or 'unknown'}:{observation_date.isoformat()}:"
            f"{lactation_number}:{days_in_milk}"
        )
        return ObservationUpsert(
            farm_id=UUID(int=0),
            cow_id=cow_id or "unknown",
            observation_date=observation_date,
            lactation_number=lactation_number,
            lactation_record_number=lactation_record_number,
            days_in_milk=days_in_milk,
            milk_kg=milk_kg,
            ecm_kg=ecm_kg,
            fat_pct=fat_pct,
            protein_pct=protein_pct,
            fat_protein_ratio=fat_protein_ratio,
            lactose_pct=lactose_pct,
            somatic_cell_count=somatic_cell_count,
            urea=urea,
            status=status,
            dry=dry,
            note=note_text or None,
            lactation_stage=derive_lactation_stage(days_in_milk, dry),
            parity=lactation_number,
            data_quality_flags=data_quality_flags,
            source_file=filename,
            source_record_key=source_record_key,
        )

    @staticmethod
    def _value(row: list[str], index: int) -> str:
        return row[index] if index < len(row) else ""

    @staticmethod
    def _float_or_none(value: str) -> float | None:
        if value == "":
            return None
        return round(float(value), 2)

    @staticmethod
    def _int_or_none(value: str) -> int | None:
        if value == "":
            return None
        return int(float(value))


class CowCsvParser:
    def __init__(
        self,
        cow_id_detector: CowIdDetector | None = None,
        lactation_parser: LactationContextParser | None = None,
        row_parser: ObservationRowParser | None = None,
    ) -> None:
        self._cow_id_detector = cow_id_detector or CowIdDetector()
        self._lactation_parser = lactation_parser or LactationContextParser()
        self._row_parser = row_parser or ObservationRowParser()

    def parse(self, filename: str, content: bytes) -> ParsedCsvFile:
        detected_cow_id = self._cow_id_detector.detect(filename)
        text = self._decode_content(content)
        reader = csv.reader(io.StringIO(text))

        current_lactation_number: int | None = None
        current_lactation_record_number: int | None = None
        observations: list[ObservationUpsert] = []
        warnings: list[ImportWarningCreate] = []
        skipped_rows = 0

        for row_number, row in enumerate(reader, start=1):
            padded = [value.strip() for value in row]
            if not any(padded):
                continue

            marker = self._lactation_parser.parse(padded)
            if marker is not None:
                current_lactation_number, current_lactation_record_number = marker
                continue

            if padded[0:2] == ["MLP", ""] or padded[1:3] == ["", "Tag"]:
                continue
            if padded[0] == "Datum" or padded[1] == "Datum":
                continue

            if current_lactation_number is None:
                skipped_rows += 1
                warnings.append(
                    ImportWarningCreate(
                        farm_id=UUID(int=0),
                        row_number=row_number,
                        warning_code="import.lactation_context_missing",
                        message="Skipped row before lactation marker.",
                        details_json={"source_filename": filename},
                    )
                )
                continue

            observation = self._row_parser.parse(
                padded,
                cow_id=detected_cow_id,
                filename=filename,
                lactation_number=current_lactation_number,
                lactation_record_number=current_lactation_record_number,
            )
            if observation is None:
                skipped_rows += 1
                warnings.append(
                    ImportWarningCreate(
                        farm_id=UUID(int=0),
                        row_number=row_number,
                        warning_code="import.row_skipped",
                        message="Skipped non-measurement row.",
                        details_json={"source_filename": filename},
                    )
                )
                continue

            observations.append(observation)
            if observation.data_quality_flags:
                warnings.append(
                    ImportWarningCreate(
                        farm_id=UUID(int=0),
                        row_number=row_number,
                        warning_code="import.data_quality_flags",
                        message="Imported row with missing or uncertain values.",
                        details_json={"flags": ",".join(observation.data_quality_flags)},
                    )
                )

        return ParsedCsvFile(
            detected_cow_id=detected_cow_id,
            observations=observations,
            warnings=warnings,
            skipped_rows=skipped_rows,
        )

    @staticmethod
    def _decode_content(content: bytes) -> str:
        for encoding in ("utf-8-sig", "utf-8", "latin-1"):
            try:
                return content.decode(encoding)
            except UnicodeDecodeError:
                continue
        raise ValueError("Unable to decode CSV file.")


def detect_cow_id(filename: str) -> str | None:
    return CowIdDetector().detect(filename)


def derive_lactation_stage(days_in_milk: int, dry: bool) -> str:
    if dry:
        return "dry"
    if days_in_milk <= 100:
        return "early"
    if days_in_milk <= 250:
        return "mid"
    return "late"


class CsvImportService:
    def __init__(self, repository: ImportRepository, parser: CowCsvParser | None = None):
        self._repository = repository
        self._parser = parser or CowCsvParser()

    async def import_files(
        self,
        *,
        farm_id: UUID,
        user_id: str,
        files: list[UploadFile],
    ) -> CsvImportResponse:
        batch = await self._repository.create_batch(farm_id, user_id, len(files))
        completed_files: list[ImportFileRecord] = []
        created_warnings: list[ImportWarningRecord] = []
        total_imported = 0
        total_updated = 0
        total_skipped = 0
        total_warnings = 0

        for upload in files:
            filename = upload.filename or "upload.csv"
            content = await upload.read()
            file_record = await self._repository.create_import_file(
                farm_id,
                batch.id,
                filename,
                detect_cow_id(filename),
                hashlib.sha256(content).hexdigest(),
            )
            try:
                parsed = self._parser.parse(filename, content)
            except Exception as exc:
                warning = await self._repository.add_warning(
                    ImportWarningCreate(
                        farm_id=farm_id,
                        import_batch_id=batch.id,
                        import_file_id=file_record.id,
                        warning_code="import.file_failed",
                        message="Failed to parse CSV file.",
                        details_json={"error": str(exc), "source_filename": filename},
                    )
                )
                created_warnings.append(warning)
                total_warnings += 1
                total_skipped += 1
                completed_files.append(
                    await self._repository.complete_import_file(
                        file_record.id,
                        status=ImportFileStatus.failed,
                        observations_imported=0,
                        observations_updated=0,
                        skipped_rows=1,
                        warnings_count=1,
                    )
                )
                continue

            file_imported = 0
            file_updated = 0
            file_warnings = 0

            for warning in parsed.warnings:
                warning_record = await self._repository.add_warning(
                    warning.model_copy(
                        update={
                            "farm_id": farm_id,
                            "import_batch_id": batch.id,
                            "import_file_id": file_record.id,
                        }
                    )
                )
                created_warnings.append(warning_record)
                file_warnings += 1

            for observation in parsed.observations:
                persisted, created = await self._repository.upsert_observation(
                    observation.model_copy(
                        update={
                            "farm_id": farm_id,
                            "import_batch_id": batch.id,
                            "import_file_id": file_record.id,
                        }
                    )
                )
                if created:
                    file_imported += 1
                else:
                    file_updated += 1

            completed_files.append(
                await self._repository.complete_import_file(
                    file_record.id,
                    status=ImportFileStatus.imported if (file_imported or file_updated) else ImportFileStatus.skipped,
                    observations_imported=file_imported,
                    observations_updated=file_updated,
                    skipped_rows=parsed.skipped_rows,
                    warnings_count=file_warnings,
                )
            )
            total_imported += file_imported
            total_updated += file_updated
            total_skipped += parsed.skipped_rows
            total_warnings += file_warnings

        report_json = {
            "files_count": len(files),
            "observations_imported": total_imported,
            "observations_updated": total_updated,
            "skipped_rows": total_skipped,
            "warnings_count": total_warnings,
        }
        completed_batch = await self._repository.complete_batch(
            batch.id,
            status=ImportBatchStatus.completed,
            observations_imported=total_imported,
            observations_updated=total_updated,
            skipped_rows=total_skipped,
            warnings_count=total_warnings,
            report_json=report_json,
        )
        return CsvImportResponse(
            batch=completed_batch,
            files=completed_files,
            warnings=created_warnings,
        )
