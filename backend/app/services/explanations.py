from typing import Callable
from uuid import UUID

from backend.app.core.config import Settings
from backend.app.domain.explanations import (
    AssistantBriefingRecord,
    AssistantCowSummaryRecord,
    CowSummaryResponse,
    ExplanationLanguage,
    ExplanationSource,
    FarmBriefingResponse,
    TaskExplanationResponse,
)
from backend.app.prompts import PromptFactory, PromptPurpose
from backend.app.repositories.analysis import AnalysisRepository
from backend.app.repositories.explanations import ExplanationRepository
from backend.app.repositories.memory import FarmMemoryRepository
from backend.app.repositories.settings import SettingsRepository
from backend.app.repositories.tasks import TaskRepository
from backend.app.services.analysis import FarmAnalysisService
from backend.app.services.explanation_builders import (
    FallbackExplanationBuilder,
    FarmOpinionBuilder,
    evidence_hash,
    field_value,
    four_sentence_limit,
)
from backend.app.services.memory_patterns import MemoryPatternService
from backend.app.services.text_generation import TextGeneratorSelector


PromptRunner = Callable[[str, str], str]


class ExplanationService:
    def __init__(
        self,
        analysis_repository: AnalysisRepository,
        settings_repository: SettingsRepository,
        task_repository: TaskRepository,
        explanation_repository: ExplanationRepository,
        settings: Settings,
        prompt_runner: PromptRunner | None = None,
        prompt_factory: PromptFactory | None = None,
        memory_repository: FarmMemoryRepository | None = None,
    ) -> None:
        self._analysis_repository = analysis_repository
        self._settings_repository = settings_repository
        self._task_repository = task_repository
        self._explanation_repository = explanation_repository
        self._memory_repository = memory_repository
        self._settings = settings
        self._prompt_runner = prompt_runner
        self._prompt_factory = prompt_factory or PromptFactory()
        self._text_generator = TextGeneratorSelector(settings, prompt_runner)
        self._fallbacks = FallbackExplanationBuilder()
        self._farm_opinions = FarmOpinionBuilder()
        self._memory_patterns = MemoryPatternService()

    async def get_latest_briefing(
        self,
        farm_id: UUID,
        *,
        language: ExplanationLanguage,
    ) -> FarmBriefingResponse | None:
        latest = await self._explanation_repository.get_latest_briefing(farm_id, language=language)
        return latest.to_response() if latest else None

    async def generate_briefing(
        self,
        farm_id: UUID,
        *,
        language: ExplanationLanguage,
    ) -> FarmBriefingResponse:
        analysis = await FarmAnalysisService(self._analysis_repository, self._settings_repository).get_latest_analysis(farm_id)
        tasks = await self._task_repository.list_tasks(farm_id)
        memory_items = []
        if self._memory_repository is not None:
            memory_items = await self._memory_repository.list_memory_items(farm_id, limit=50)
        open_tasks = [task for task in tasks if field_value(task.status) == "open"]
        pattern_matches = self._memory_patterns.match_tasks(open_tasks, memory_items)
        context = {
            "summary": analysis.summary.model_dump(mode="json") if analysis.summary else None,
            "bottleneck": analysis.bottleneck.model_dump(mode="json") if analysis.bottleneck else None,
            "attention_cows": [cow.model_dump(mode="json") for cow in analysis.cows_needing_attention[:5]],
            "open_tasks": [task.model_dump(mode="json") for task in open_tasks[:5]],
            "farm_memory": [item.model_dump(mode="json") for item in memory_items[:10]],
            "pattern_matches": [match.model_dump(mode="json") for match in pattern_matches],
            "human_checkpoint": {
                "required": True,
                "allowed_actions": ["review_tasks", "complete_task", "dismiss_task"],
                "rule": "The LLM may explain and order the plan, but the farmer decides which tasks to act on.",
            },
        }
        opinion = self._farm_opinions.build(language, analysis, tasks)
        prompt = self._prompt_factory.get(PromptPurpose.farm_briefing).render(language=language, payload=context)
        fallback_text = self._fallbacks.briefing(language, analysis, tasks)
        text, source, model = await self._text_generator.generate(prompt.text, fallback_text)
        briefing = await self._explanation_repository.create_briefing(
            AssistantBriefingRecord(
                farm_id=farm_id,
                language=language,
                source=source,
                text=text,
                model=model,
                context_json=context,
                **opinion,
            )
        )
        return briefing.to_response()

    async def explain_task(
        self,
        farm_id: UUID,
        task_id: UUID,
        *,
        language: ExplanationLanguage,
    ) -> TaskExplanationResponse | None:
        task = await self._task_repository.get_task(farm_id, task_id)
        if task is None:
            return None
        if task.expanded_explanation:
            return TaskExplanationResponse(
                task_id=task_id,
                language=language,
                source=ExplanationSource.cached,
                text=task.expanded_explanation,
                model=None,
        )
        prompt = self._prompt_factory.get(PromptPurpose.task_explanation).render(language=language, payload=task)
        fallback_text = self._fallbacks.task(language, task)
        text, source, model = await self._text_generator.generate(prompt.text, fallback_text)
        await self._task_repository.save_task_explanation(farm_id, task_id, text)
        return TaskExplanationResponse(task_id=task_id, language=language, source=source, text=text, model=model)

    async def summarize_cow(
        self,
        farm_id: UUID,
        cow_id: str,
        *,
        language: ExplanationLanguage,
    ) -> CowSummaryResponse | None:
        analysis_service = FarmAnalysisService(self._analysis_repository, self._settings_repository)
        cow_analysis = await analysis_service.analyze_cow(farm_id, cow_id)
        if not cow_analysis.metrics:
            return None

        latest_metric = cow_analysis.metrics[0]
        latest_findings = [
            finding for finding in cow_analysis.findings if finding.observation_id == latest_metric.cow_observation_id
        ]
        tasks = [
            task
            for task in await self._task_repository.list_tasks(farm_id)
            if task.cow_id == cow_id and field_value(task.status) == "open"
        ]
        context = {
            "cow_id": cow_id,
            "latest_metric": latest_metric.model_dump(mode="json"),
            "latest_findings": [finding.model_dump(mode="json") for finding in latest_findings],
            "open_tasks": [task.model_dump(mode="json") for task in tasks[:3]],
        }
        context_hash = evidence_hash(context)
        cached = await self._explanation_repository.get_cow_summary(
            farm_id,
            cow_id,
            language=language,
            evidence_hash=context_hash,
        )
        if cached:
            response = cached.to_response()
            response.source = ExplanationSource.cached
            return response

        prompt = self._prompt_factory.get(PromptPurpose.cow_summary).render(language=language, payload=context)
        fallback_text = self._fallbacks.cow_summary(language, cow_id, latest_metric, latest_findings, tasks)
        text, source, model = await self._text_generator.generate(prompt.text, fallback_text)
        summary = await self._explanation_repository.create_cow_summary(
            AssistantCowSummaryRecord(
                farm_id=farm_id,
                cow_id=cow_id,
                language=language,
                source=source,
                text=four_sentence_limit(text),
                evidence_hash=context_hash,
                model=model,
                context_json=context,
            )
        )
        return summary.to_response()
