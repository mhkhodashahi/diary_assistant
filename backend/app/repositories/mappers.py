from collections.abc import Sequence

from backend.app.domain.analysis import AnalysisFindingRecord, ObservationMetricRecord
from backend.app.domain.explanations import AssistantBriefingRecord, AssistantCowSummaryRecord
from backend.app.domain.imports import CowObservation
from backend.app.domain.memory import FarmMemoryItemRecord
from backend.app.domain.tasks import AssistantTaskRecord, TaskEventRecord


class AnalysisMapper:
    @staticmethod
    def observation_from_row(row: dict[str, object]) -> CowObservation:
        return CowObservation.model_validate(row)

    @staticmethod
    def metric_from_row(row: dict[str, object]) -> ObservationMetricRecord:
        return ObservationMetricRecord.model_validate(row)

    @staticmethod
    def metric_to_row(metric: ObservationMetricRecord) -> dict[str, object]:
        return metric.model_dump(mode="json")

    @staticmethod
    def finding_from_row(row: dict[str, object]) -> AnalysisFindingRecord:
        return AnalysisFindingRecord.model_validate(row)

    @staticmethod
    def finding_to_row(finding: AnalysisFindingRecord) -> dict[str, object]:
        return finding.model_dump(mode="json")


class TaskMapper:
    @staticmethod
    def finding_from_row(row: dict[str, object]) -> AnalysisFindingRecord:
        return AnalysisFindingRecord.model_validate(row)

    @staticmethod
    def task_from_row(row: dict[str, object]) -> AssistantTaskRecord:
        return AssistantTaskRecord.model_validate(row)

    @staticmethod
    def task_to_row(task: AssistantTaskRecord) -> dict[str, object]:
        return task.model_dump(mode="json")

    @staticmethod
    def event_from_row(row: dict[str, object]) -> TaskEventRecord:
        return TaskEventRecord.model_validate(row)

    @staticmethod
    def event_to_row(event: TaskEventRecord) -> dict[str, object]:
        return event.model_dump(mode="json")


class ExplanationMapper:
    @staticmethod
    def briefing_from_row(row: dict[str, object]) -> AssistantBriefingRecord:
        return AssistantBriefingRecord.model_validate(row)

    @staticmethod
    def briefing_to_row(briefing: AssistantBriefingRecord) -> dict[str, object]:
        return briefing.model_dump(mode="json")

    @staticmethod
    def cow_summary_from_row(row: dict[str, object]) -> AssistantCowSummaryRecord:
        return AssistantCowSummaryRecord.model_validate(row)

    @staticmethod
    def cow_summary_to_row(summary: AssistantCowSummaryRecord) -> dict[str, object]:
        return summary.model_dump(mode="json")


class MemoryMapper:
    @staticmethod
    def memory_item_from_row(row: dict[str, object]) -> FarmMemoryItemRecord:
        return FarmMemoryItemRecord.model_validate(row)

    @staticmethod
    def memory_item_to_row(item: FarmMemoryItemRecord) -> dict[str, object]:
        return item.model_dump(mode="json")


def rows_from_models(records: Sequence[object]) -> list[dict[str, object]]:
    return [record.model_dump(mode="json") for record in records if hasattr(record, "model_dump")]
