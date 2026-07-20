from enum import Enum

from backend.app.prompts.base import PromptTemplate
from backend.app.prompts.briefing import FarmBriefingPrompt
from backend.app.prompts.cow_summary import CowSummaryPrompt
from backend.app.prompts.task_explanation import TaskExplanationPrompt


class PromptPurpose(str, Enum):
    farm_briefing = "farm_briefing"
    task_explanation = "task_explanation"
    cow_summary = "cow_summary"


class PromptFactory:
    def __init__(self, prompts: list[PromptTemplate] | None = None) -> None:
        prompt_templates = prompts or [
            FarmBriefingPrompt(),
            TaskExplanationPrompt(),
            CowSummaryPrompt(),
        ]
        self._prompts = {PromptPurpose(prompt.prompt_id): prompt for prompt in prompt_templates}

    def get(self, purpose: PromptPurpose) -> PromptTemplate:
        return self._prompts[purpose]
